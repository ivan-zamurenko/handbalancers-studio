"""One real PostgreSQL change and receipt even when two connections race."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from studio.main import create_app
from studio.shared.authorization import AccessDenied
from studio.shared.context import Actor

from server.tests.integration.database import test_auth_storage as storage
from server.tests.security.accounts import test_profile_preferences as support
from server.tests.support.actors import role_session

USER = storage.USER
database_engine = storage.database_engine
storage_db = storage.storage_db
flow = support.flow
device = support.device


@pytest.fixture
def api():
    assert find_spec("studio.shared.idempotency"), "missing command receipt module"
    from studio.shared import idempotency

    return idempotency


def check_permission(session):
    if session.scalar(text("SELECT role FROM studio.users")) != "member":
        raise AccessDenied


def run(
    api,
    db,
    key,
    *,
    user=USER,
    operation="test.change",
    payload=None,
    authorize=check_permission,
    fail=False,
    barrier=None,
):
    with role_session(db, "studio_web", user) as session:
        if barrier:
            barrier.wait(timeout=10)

        def effect(connection):
            # Real RLS-protected write that deliberately has no per-command uniqueness.
            connection.execute(
                text(
                    "INSERT INTO studio.user_preferences (user_id,theme_preference) "
                    "VALUES (:id,'dark') ON CONFLICT (user_id) DO UPDATE "
                    "SET revision=studio.user_preferences.revision+1"
                ),
                {"id": user},
            )
            if fail:
                raise RuntimeError("abort")
            return api.Receipt(uuid4(), 201)

        return api.execute_once(
            session,
            Actor(user),
            operation=operation,
            key=key,
            payload={"a": 1, "b": 2} if payload is None else payload,
            authorize=authorize,
            effect=effect,
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )


def counts(db, key):
    with db.connect() as conn:
        return (
            conn.scalar(
                text("SELECT revision FROM studio.user_preferences WHERE user_id=:id"), {"id": USER}
            )
            or 0,
            conn.scalar(
                text(
                    "SELECT count(*) FROM studio_private.idempotency_records WHERE idempotency_key=:key"
                ),
                {"key": key},
            ),
        )


def test_same_key_same_result(api, storage_db):
    key = uuid4().hex
    before, _ = counts(storage_db, key)
    one = run(api, storage_db, key)
    assert one.status_code == 201
    assert run(api, storage_db, key, payload={"b": 2, "a": 1}) == one
    assert counts(storage_db, key) == (before + 1, 1)
    assert run(api, storage_db, key, operation="different") != one


def test_same_key_other_payload(api, storage_db):
    key = uuid4().hex
    run(api, storage_db, key)
    before = counts(storage_db, key)
    app = create_app({"app_env": "test"})

    @app.post("/probe")
    def probe():
        run(api, storage_db, key, payload={"a": 2, "b": 1})

    with TestClient(app) as client:
        response = client.post("/probe")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "idempotency_mismatch"
        assert key not in response.text
        assert response.headers["cache-control"] == "no-store"
    assert counts(storage_db, key) == before


def test_actor_scope(api, device):
    open_device, db, _ = device
    other = UUID(open_device().get("/api/me/profile").json()["id"])
    key = uuid4().hex
    first = run(api, db, key)
    second = run(api, db, key, user=other)
    assert first != second
    with role_session(db, "studio_web", other) as session:
        assert session.scalars(
            text(
                "SELECT response_resource_id FROM studio.command_receipts WHERE idempotency_key=:k"
            ),
            {"k": key},
        ).all() == [second.resource_id]
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", other) as session:
        session.execute(text("UPDATE studio.command_receipts SET response_code=202"))
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", other) as session:
        session.execute(text("SELECT * FROM studio_private.idempotency_records"))


def test_concurrent_receipt(api, storage_db):
    key = uuid4().hex
    before, _ = counts(storage_db, key)
    barrier = Barrier(2)
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(run, api, storage_db, key, barrier=barrier) for _ in range(2)]
        one, two = [future.result(timeout=15) for future in futures]
    assert one == two
    assert counts(storage_db, key) == (before + 1, 1)


def test_failed_effect_and_revoked_replay(api, storage_db):
    key = uuid4().hex
    before = counts(storage_db, key)
    with pytest.raises(RuntimeError, match="abort"):
        run(api, storage_db, key, fail=True)
    assert counts(storage_db, key) == before
    run(api, storage_db, key)

    def denied(session):
        raise AccessDenied

    with pytest.raises(AccessDenied):
        run(api, storage_db, key, authorize=denied)
    assert counts(storage_db, key) == (before[0] + 1, 1)


@pytest.mark.parametrize("key", ["", "x" * 129, "a\nb", " bad "])
def test_invalid_key(api, storage_db, key):
    before = counts(storage_db, key)
    with pytest.raises(ValueError):
        run(api, storage_db, key)
    assert counts(storage_db, key) == before


def test_cannot_record_for_another_actor(api, device):
    open_device, db, _ = device
    other = UUID(open_device().get("/api/me/profile").json()["id"])
    key = uuid4().hex
    with pytest.raises(ProgrammingError) as error, role_session(db, "studio_web", other) as session:
        session.execute(
            text("""
INSERT INTO studio.command_receipts
    (actor_user_id,operation,idempotency_key,request_hash,response_resource_id,response_code,expires_at)
VALUES (:user,'publish',:key,repeat('a',64),gen_random_uuid(),201,now()+interval '1 day')
"""),
            {"user": USER, "key": key},
        )
    assert error.value.orig.sqlstate == "44000"
    assert counts(db, key)[1] == 0


def test_wrong_transaction_identity_fails_before_effect(api, storage_db):
    with pytest.raises(AccessDenied), role_session(storage_db, "studio_web", USER) as session:
        api.execute_once(
            session,
            Actor(uuid4()),
            operation="publish",
            key=uuid4().hex,
            payload={},
            authorize=lambda _: pytest.fail("wrong actor reached guard"),
            effect=lambda _: pytest.fail("wrong actor reached effect"),
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
