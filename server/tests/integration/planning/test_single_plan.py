"""A paused or active personal plan is unique even across web transactions."""

from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.programs import test_program_identity as identity
from server.tests.support.actors import role_session

database_engine = identity.database_engine
storage_db = identity.storage_db
flow = identity.flow
device = identity.device
coach = identity.coach
READY = frozenset({"training_write", "ai_guidance", "weekly_human_review"})


def current(db, owner, *, ready=READY, barrier=None):
    from studio.planning.plans import ensure_current

    with role_session(db, "studio_web", owner) as session:
        if barrier:
            barrier.wait(timeout=10)
        return ensure_current(session, Actor(owner), ready=ready)


def test_concurrent_create_one_plan(coach):
    _, db, owner = identity.member(coach)
    with db.connect() as conn:
        assert conn.scalar(text("SELECT to_regclass('studio.training_plans')")), "missing plan root"
    start = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: current(db, owner, barrier=start), range(2)))
    first, second = results
    assert first == second
    assert first.status == "active" and first.user_id == owner
    assert first.row_version == first.context_revision == 1
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.training_plans WHERE user_id=:u"), {"u": owner}
            )
            == 1
        )


def test_paused_counts_current(coach):
    _, db, owner = identity.member(coach)
    original = current(db, owner)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_plans SET status='paused' WHERE user_id=:u"), {"u": owner}
        )
    paused = current(db, owner)
    assert paused.id == original.id and paused.status == "paused"
    with db.begin() as writer:
        with pytest.raises(IntegrityError), writer.begin_nested():
            writer.execute(
                text(
                    "INSERT INTO studio.training_plans(user_id,management_mode) VALUES (:u,'self')"
                ),
                {"u": owner},
            )
        writer.execute(
            text(
                "UPDATE studio.training_plans SET status='archived',archived_at=now() WHERE user_id=:u"
            ),
            {"u": owner},
        )
    assert current(db, owner).id != original.id
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.training_plans WHERE user_id=:u"), {"u": owner}
            )
            == 2
        )


@pytest.mark.parametrize(
    "plan,mode",
    [("essential", "self"), ("plus", "ai"), ("pro", "coach"), ("pro-plus", "coach")],
)
def test_management_from_entitlement(coach, plan, mode):
    from studio.planning.plans import ensure_current

    _, db, owner = identity.member(coach, plan)
    with pytest.raises(AccessDenied):
        current(db, owner, ready=frozenset())
    with pytest.raises(TypeError), role_session(db, "studio_web", owner) as web:
        ensure_current(web, Actor(owner), ready=READY, management_mode="coach")
    result = current(db, owner)
    assert result.management_mode == mode
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", owner) as web:
        web.execute(
            text("UPDATE studio.training_plans SET management_mode='ai' WHERE user_id=:u"),
            {"u": owner},
        )
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.subscriptions SET status='canceled',row_version=row_version+1 WHERE user_id=:u"
            ),
            {"u": owner},
        )
    with pytest.raises(SubscriptionRequired):
        current(db, owner)
    with role_session(db, "studio_web", owner) as web:
        assert web.scalar(text("SELECT studio.ensure_current_plan(1)")) is None


def test_mode_change_invalidates_context_once(coach):
    _, db, owner = identity.member(coach)
    before = current(db, owner)
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.subscriptions SET plan_code='plus',row_version=row_version+1 WHERE user_id=:u"
            ),
            {"u": owner},
        )
    with role_session(db, "studio_web", owner) as web:
        assert web.scalar(text("SELECT studio.ensure_current_plan(1)")) is None
    with pytest.raises(AccessDenied):
        current(db, owner, ready=frozenset({"training_write"}))
    after = current(db, owner)
    assert after.id == before.id and after.management_mode == "ai"
    assert after.context_revision == after.row_version == 2
    assert current(db, owner) == after


def test_owner_chain(coach):
    from studio.planning.plans import ensure_current

    _, db, owner = identity.member(coach)
    result = current(db, owner)
    with role_session(db, "studio_web", USER) as other:
        assert not other.scalar(text("SELECT count(*) FROM studio.training_plans"))
        assert other.scalar(text("SELECT studio.ensure_current_plan(1)")) is None
        with pytest.raises(ResourceHidden):
            ensure_current(other, Actor(owner), ready=READY)
    # Real FK on a permanent table, rolled back with the test-only transaction.
    with db.connect() as writer:
        writer.execute(
            text("""
CREATE TABLE studio.plan_child(plan uuid, owner_id uuid, FOREIGN KEY(plan,owner_id)
REFERENCES studio.training_plans(id,user_id))
""")
        )
        add = text("INSERT INTO studio.plan_child VALUES (:p,:u)")
        writer.execute(add, {"p": result.id, "u": owner})
        with pytest.raises(IntegrityError), writer.begin_nested():
            writer.execute(add, {"p": result.id, "u": USER})
        for column in ("row_version", "context_revision"):
            with pytest.raises(IntegrityError), writer.begin_nested():
                writer.execute(
                    text(f"UPDATE studio.training_plans SET {column}=0 WHERE user_id=:u"),
                    {"u": owner},
                )
    for role in ("studio_worker", "studio_auth_runtime"):
        with pytest.raises(ProgrammingError), role_session(db, role, owner) as session:
            session.execute(text("SELECT studio.ensure_current_plan(1)"))


def test_command_rollback(coach):
    from studio.planning.plans import ensure_current

    _, db, owner = identity.member(coach)
    with pytest.raises(RuntimeError, match="abort"), role_session(db, "studio_web", owner) as web:
        original = ensure_current(web, Actor(owner), ready=READY)
        raise RuntimeError("abort")
    replacement = current(db, owner)
    assert original.id != replacement.id


def test_revoked_after_preflight_before_lock(coach):
    from studio.planning.plans import ensure_current

    _, db, owner = identity.member(coach)
    connections = Queue()

    def create():
        with role_session(db, "studio_web", owner) as web:
            connections.put(web.scalar(text("SELECT pg_backend_pid()")))
            ensure_current(web, Actor(owner), ready=READY)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with db.begin() as writer:
            writer.execute(text("SELECT id FROM studio.users WHERE id=:u FOR UPDATE"), {"u": owner})
            pending = pool.submit(create)
            pid = connections.get(timeout=5)
            limit = monotonic() + 5
            blocked = text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))")
            while not writer.scalar(blocked, {"pid": pid}):
                assert monotonic() < limit, "Plan writer never reached the member lock"
                sleep(0.01)
            writer.execute(
                text(
                    "UPDATE studio.subscriptions SET status='canceled', row_version=row_version+1 WHERE user_id=:u"
                ),
                {"u": owner},
            )
        with pytest.raises(SubscriptionRequired):
            pending.result(timeout=5)
    with db.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM studio.training_plans WHERE user_id=:u"), {"u": owner}
        )
