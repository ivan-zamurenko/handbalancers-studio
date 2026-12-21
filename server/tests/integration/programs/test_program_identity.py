"""Private program roots and first drafts under the actual application role."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from studio.accounts import roles

from server.tests.integration.catalog import test_browse_access as support
from server.tests.integration.database.test_auth_storage import USER
from server.tests.support.actors import role_session

database_engine = support.database_engine
storage_db = support.storage_db
flow = support.flow
device = support.device
coach = support.coach
URL = "/api/programs"
DRAFT = {"title": "Стійка на руках"}


def member(coach, plan="essential"):
    client, db, actor, auth_id = coach
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    if plan:
        support.subscribe(db, actor, plan)
    return client, db, actor


def create(client, **values):
    response = client.post(URL, json={**DRAFT, **values})
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    return response.json()


@pytest.mark.parametrize("plan", ["essential", "plus", "pro", "pro-plus"])
def test_member_private_only(coach, plan):
    client, db, actor = member(coach, plan)
    assert client.post(URL, json={**DRAFT, "visibility": "catalog"}).status_code == 403
    draft = create(client)
    assert draft["visibility"] == "private" and draft["kind"] == "regular"
    assert (
        client.patch(
            f"{URL}/{draft['id']}",
            json={"expected_revision": 1, "visibility": "catalog", "title": "x"},
        ).status_code
        == 422
    )
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.programs(owner_user_id, visibility, title, kind) VALUES (:id,'catalog','x','regular')"
            ),
            {"id": actor},
        )


def test_new_program_draft(coach):
    client, db, actor = member(coach)
    draft = create(client)
    assert draft["revision"] == draft["version_number"] == 1
    assert draft["publication_state"] == "draft"
    assert "owner_user_id" not in draft
    with db.connect() as conn:
        row = conn.execute(
            text("""
SELECT owner_user_id, created_by_user_id, created_actor_type, v.id, version_number, publication_state
FROM studio.programs p JOIN studio.program_versions v ON p.id=v.program_id WHERE p.id=:id
"""),
            {"id": draft["id"]},
        ).one()
        assert tuple(row) == (actor, actor, "member", UUID(draft["version_id"]), 1, "draft")
    path = f"{URL}/{draft['id']}"
    assert client.get(path).json() == draft
    edit = {"title": "  Новий заголовок  ", "expected_revision": 1}
    update = client.patch(path, json=edit)
    assert update.status_code == 200 and update.json() == {
        **draft,
        "title": "Новий заголовок",
        "revision": 2,
    }
    assert client.patch(path, json=edit).status_code == 409
    assert client.get(path).json() == update.json()


def test_kind_regular_assessment(coach):
    client, db, actor, auth = coach
    catalog = create(client, kind="assessment", visibility="catalog")
    assert catalog["visibility"] == "catalog" and catalog["kind"] == "assessment"
    assert create(client, visibility="private")["kind"] == "regular"
    assert client.post(URL, json={**DRAFT, "kind": "training"}).status_code == 422
    with db.begin() as conn:
        roles.revoke_coach(conn, auth, actor="operator")
    support.subscribe(db, actor, "pro-plus")
    assert client.post(URL, json={**DRAFT, "kind": "assessment"}).status_code == 403
    assert client.get(f"{URL}/{catalog['id']}").status_code == 404


def test_owner_access(coach):
    client, db, actor = member(coach)
    mine = create(client)
    with db.begin() as conn:
        other = conn.scalar(
            text(
                "INSERT INTO studio.programs(owner_user_id, visibility, title, kind) VALUES (:id,'private','hidden','regular') RETURNING id"
            ),
            {"id": USER},
        )
        conn.execute(
            text(
                "INSERT INTO studio.program_versions(program_id, version_number, created_by_user_id, created_actor_type) VALUES (:id,1,:actor,'member')"
            ),
            {"id": other, "actor": USER},
        )
    for target in [other, uuid4()]:
        assert client.get(f"{URL}/{target}").status_code == 404
        assert (
            client.patch(f"{URL}/{target}", json={"title": "x", "expected_revision": 1}).status_code
            == 404
        )
    with role_session(db, "studio_web", actor) as session:
        assert (
            session.scalar(
                text("SELECT count(*) FROM studio.program_versions WHERE program_id=:id"),
                {"id": other},
            )
            == 0
        )
        assert (
            session.execute(
                text("UPDATE studio.programs SET title='x' WHERE id=:id"), {"id": other}
            ).rowcount
            == 0
        )
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "UPDATE studio.program_versions SET publication_state='published' WHERE program_id=:id"
            ),
            {"id": mine["id"]},
        )
    # Version 1, fresh root, otherwise valid fields. Only ownership should fail.
    with db.begin() as conn:
        bare = conn.scalar(
            text(
                "INSERT INTO studio.programs(owner_user_id, visibility, title, kind) VALUES (:id,'private','bare','regular') RETURNING id"
            ),
            {"id": USER},
        )
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.program_versions(program_id,version_number,created_by_user_id,created_actor_type) VALUES (:id,1,:actor,'member')"
            ),
            {"id": bare, "actor": actor},
        )


def test_expiry_and_input(coach):
    client, db, actor = member(coach, None)
    assert client.post(URL, json=DRAFT, headers={"X-Plan": "pro"}).status_code == 402
    support.subscribe(db, actor, "plus")
    for bad in [
        {"title": " "},
        {"title": "x\x00"},
        {"owner_user_id": str(USER)},
        {"created_actor_type": "coach"},
        {"publication_state": "published"},
    ]:
        assert client.post(URL, json={**DRAFT, **bad}).status_code == 422
    assert client.post(URL, json=DRAFT, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    draft = create(client)
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert (
        client.patch(
            f"{URL}/{draft['id']}", json={"expected_revision": 1, "title": "x"}
        ).status_code
        == 402
    )
    assert client.get(f"{URL}/{uuid4()}").status_code == 404
    with role_session(db, "studio_web", actor) as session:
        assert (
            session.execute(
                text("UPDATE studio.programs SET title='x' WHERE owner_user_id=:id"), {"id": actor}
            ).rowcount
            == 0
        )


def test_concurrent_patch(device):
    open_device, db, _ = device
    clients = [open_device(), open_device()]
    actor = UUID(clients[0].get("/api/me/profile").json()["id"])
    support.subscribe(db, actor, "essential")
    draft = create(clients[0])
    path = f"{URL}/{draft['id']}"
    barrier = Barrier(2)

    def edit(i):
        barrier.wait(timeout=5)
        return clients[i].patch(path, json={"title": f"Title {i}", "expected_revision": 1})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(edit, (0, 1)))
    assert sorted(result.status_code for result in results) == [200, 409]
    saved = next(result.json() for result in results if result.status_code == 200)
    assert saved["revision"] == 2 and clients[0].get(path).json() == saved


def test_failed_version_insert_rolls_back_root(coach):
    client, db, actor = member(coach)
    with db.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE studio.program_versions ADD CONSTRAINT fixture_failure CHECK(false) NOT VALID"
            )
        )
    try:
        assert client.post(URL, json=DRAFT).status_code == 503
        with db.connect() as conn:
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM studio.programs WHERE owner_user_id=:id"),
                    {"id": actor},
                )
                == 0
            )
    finally:
        with db.begin() as conn:
            conn.execute(
                text("ALTER TABLE studio.program_versions DROP CONSTRAINT fixture_failure")
            )


def test_same_reference_time_as_rls(coach):
    from datetime import UTC, datetime, timedelta
    from time import sleep

    from studio.programs import service
    from studio.shared.authorization import SubscriptionRequired
    from studio.shared.context import Actor

    _, db, actor = member(coach)
    with role_session(db, "studio_web", actor) as session:
        # A concurrent renewal becomes visible after the command starts.
        start = session.scalar(text("SELECT transaction_timestamp()")) + timedelta(microseconds=1)
        with db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE studio.subscriptions SET current_period_start=:start WHERE user_id=:id"
                ),
                {"start": start, "id": actor},
            )
        delta = (start - datetime.now(UTC)).total_seconds()
        assert delta < 3
        sleep(max(0, delta))
        with pytest.raises(SubscriptionRequired):
            service._authorize(session, Actor(actor), actor, "private", "regular")
