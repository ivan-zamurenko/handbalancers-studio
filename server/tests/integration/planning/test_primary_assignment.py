"""Authenticated coach action and plan-level constraints under PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from server.tests.integration.onboarding import test_coach_access as links
from server.tests.integration.programs import test_clone_derivative as source
from server.tests.support.actors import role_session
from tools import local_stack

database_engine = links.database_engine
storage_db = links.storage_db
flow = links.flow
device = links.device
coach = links.coach


def new_member(db, actor, plan="pro"):
    member, auth = uuid4(), uuid4()
    local_stack.execute_local_sql(
        local_stack.verify_container("test"),
        f"\\connect {db.url.database}\nINSERT INTO auth.users VALUES ('{auth}');",
    )
    with db.begin() as writer:
        writer.execute(
            text(
                "INSERT INTO studio.users(id,auth_user_id,locale,timezone) VALUES (:id,:auth,'uk','Europe/Kyiv')"
            ),
            {"id": member, "auth": auth},
        )
        writer.execute(links.GRANT, {"coach": actor, "member": member})
    source.workouts.identity.support.subscribe(db, member, plan)
    return member


def path(member):
    return f"/api/coach/clients/{member}/assignments"


def body(tree, previous=None):
    data = {
        "program_version_id": tree["version_id"],
        "starts_on": (datetime.now(UTC).date() + timedelta(days=4)).isoformat(),
        "expected_revision": 0,
    }
    if previous:
        data.update(
            training_plan_id=previous["training_plan_id"],
            expected_revision=previous["plan_revision"],
            replaces_assignment_id=previous["id"],
        )
    return data


def prepare(coach, plan="pro", *, training=True, review=True):
    client, db, actor, _ = coach
    client.app.state.settings = client.app.state.settings.model_copy(
        update={"training_write_ready": training, "weekly_human_review_ready": review}
    )
    member = new_member(db, actor, plan)
    tree = source.source(client, "catalog")
    return client, db, member, tree


def test_one_current_primary(coach):
    client, db, member, tree = prepare(coach)
    response = client.post(path(member), json=body(tree))
    assert response.status_code == 201
    assignment = response.json()
    assert assignment["status"] == "pending"
    assert assignment["program_version_id"] == tree["version_id"]
    assert response.headers["cache-control"] == "no-store"
    with db.begin() as conn:
        for state in ("pending", "active", "paused"):
            conn.execute(
                text("UPDATE studio.user_programs SET status=:s WHERE user_id=:u"),
                {"s": state, "u": member},
            )
            with pytest.raises(IntegrityError) as duplicate, conn.begin_nested():
                conn.execute(
                    text("""
INSERT INTO studio.user_programs (user_id,training_plan_id,program_version_id,assignment_source,
    assignment_role,status,starts_on,timezone_snapshot,schedule_snapshot,assigned_by_user_id)
SELECT user_id,training_plan_id,program_version_id,assignment_source,assignment_role,
   'active',starts_on,timezone_snapshot,schedule_snapshot,assigned_by_user_id
FROM studio.user_programs WHERE user_id=:u
"""),
                    {"u": member},
                )
            assert duplicate.value.orig.diag.constraint_name == "uq_current_primary"
    with role_session(db, "studio_web", member) as web:
        assert web.scalar(text("SELECT id FROM studio.user_programs")) == UUID(assignment["id"])
    with role_session(db, "studio_web", links.USER) as other:
        assert other.scalar(text("SELECT count(*) FROM studio.user_programs")) == 0
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", member) as web:
        web.execute(text("DELETE FROM studio.user_programs"))


def test_wrong_user_plan_rejected(coach):
    client, db, member, tree = prepare(coach)
    created = client.post(path(member), json=body(tree)).json()
    other = new_member(db, coach[2])
    assert client.post(path(other), json=body(tree, created)).status_code == 409
    with db.begin() as writer:
        with pytest.raises(IntegrityError) as failure, writer.begin_nested():
            writer.execute(
                text("UPDATE studio.user_programs SET user_id=:u WHERE id=:id"),
                {"u": other, "id": created["id"]},
            )
        assert failure.value.orig.sqlstate == "23503"
        assert not writer.scalar(
            text("SELECT id FROM studio.training_plans WHERE user_id=:u"), {"u": other}
        )


def test_published_source_required(coach):
    client, db, member, tree = prepare(coach)
    draft = source.workouts.identity.create(client, visibility="catalog")
    for invalid in [draft, source.source(client), source.source(client, "catalog", "assessment")]:
        assert client.post(path(member), json=body(invalid)).status_code == 404
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.programs SET archived_at=now() WHERE id=:id"), {"id": tree["id"]}
        )
    assert client.post(path(member), json=body(tree)).status_code == 404
    with db.connect() as conn:
        assert not conn.scalar(
            text("SELECT id FROM studio.training_plans WHERE user_id=:u"), {"u": member}
        )


def test_superseded_retained(coach):
    client, db, member, tree = prepare(coach, "pro-plus")
    replacement = source.source(client, "catalog")
    original = client.post(path(member), json=body(tree)).json()
    change = body(replacement, original)
    assert (
        client.post(path(member), json={**change, "replaces_assignment_id": None}).status_code
        == 409
    )
    res = client.post(path(member), json=change)
    assert res.status_code == 201
    latest = res.json()
    assert latest["plan_revision"] == original["plan_revision"] + 1
    assert client.post(path(member), json=change).status_code == 409
    with db.connect() as conn:
        history = conn.execute(
            text("""
SELECT program_version_id,status,replaces_assignment_id,assigned_by_user_id,timezone_snapshot
FROM studio.user_programs WHERE user_id=:u ORDER BY created_at
"""),
            {"u": member},
        ).all()
        assert [tuple(r) for r in history] == [
            (UUID(tree["version_id"]), "superseded", None, coach[2], "Europe/Kyiv"),
            (
                UUID(replacement["version_id"]),
                "pending",
                UUID(original["id"]),
                coach[2],
                "Europe/Kyiv",
            ),
        ]
        root = conn.execute(
            text(
                "SELECT management_mode,row_version,context_revision FROM studio.training_plans WHERE user_id=:u"
            ),
            {"u": member},
        ).one()
        assert tuple(root) == ("coach", latest["plan_revision"], latest["plan_revision"])


def test_coach_access_and_subscription(coach):
    client, db, member, tree = prepare(coach)
    data = body(tree)
    assert (
        client.post(path(member), json=data, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    )
    assert client.post(path(member), json={**data, "assignment_source": "self"}).status_code == 422
    assert client.post(path(member), json={**data, "starts_on": "2001-01-01"}).status_code == 422
    assert client.post(path(links.USER), json=data).status_code == 404
    for tier in ("essential", "plus"):
        user = new_member(db, coach[2], tier)
        assert client.post(path(user), json=data).status_code == 403
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.coach_member_access SET status='revoked',revoked_at=now() WHERE user_id=:u"
            ),
            {"u": member},
        )
    assert client.post(path(member), json=data).status_code == 404
    with role_session(db, "studio_web", coach[2]) as session:
        assert (
            session.scalar(
                text("SELECT studio.assign_primary(:u,:v,current_date,NULL,0,NULL)"),
                {"u": member, "v": tree["version_id"]},
            )
            is None
        )
    source.workouts.identity.member(coach)
    assert client.post(path(member), json=data).status_code == 403


def test_two_tabs_cannot_silently_replace(coach):
    client, db, member, tree = prepare(coach)
    start = Barrier(2)

    def create(_):
        start.wait(timeout=10)
        return client.post(path(member), json=body(tree)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 409]
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.user_programs WHERE user_id=:u"), {"u": member}
            )
            == 1
        )


@pytest.mark.parametrize(("training", "review"), [(False, False), (False, True), (True, False)])
def test_unready_workflow_is_closed(coach, training, review):
    client, db, member, tree = prepare(coach, training=training, review=review)
    assert client.post(path(member), json=body(tree)).status_code == 403
    with db.connect() as conn:
        assert not conn.scalar(
            text("SELECT id FROM studio.training_plans WHERE user_id=:u"), {"u": member}
        )


def test_lost_response_recovers_current_anchor(coach):
    client, db, member, tree = prepare(coach)
    first = client.post(path(member), json=body(tree)).json()
    replay = client.post(path(member), json=body(tree))
    assert replay.status_code == 409
    assert replay.json()["current"] == {
        "training_plan_id": first["training_plan_id"],
        "plan_revision": first["plan_revision"],
        "replaces_assignment_id": first["id"],
        "plan_status": "active",
    }
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:u"),
            {"u": member},
        )
    denied = client.post(path(member), json=body(tree))
    assert denied.status_code == 403 and "current" not in denied.json()
