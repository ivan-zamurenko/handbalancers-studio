"""One real occurrence, a pinned source, and no inferred time of day."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.shared.authorization import ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.planning import test_primary_assignment as assignments
from server.tests.integration.planning import test_training_weeks as weeks
from server.tests.support.actors import role_session

database_engine = assignments.database_engine
storage_db = assignments.storage_db
flow = assignments.flow
device = assignments.device
coach = assignments.coach


def published(client, *, visibility="catalog", kind="regular", standalone=True):
    pub = assignments.source.pub
    workouts = assignments.source.workouts
    exercise = pub.t.p.published(client)
    tree = workouts.identity.create(client, visibility=visibility, kind=kind)
    workout = workouts.add(client, tree, 1, standalone_allowed=standalone)
    block = pub.t.p.blocks.add(client, workout, 2)
    item = pub.t.p.add(client, block, exercise, 3)
    assert pub.t.put(client, item, [pub.t.REPS], 4).status_code == 200
    assert pub.publish(client, tree, 5, uuid4().hex).status_code == 201
    return {
        "program_version_id": UUID(tree["version_id"]),
        "program_workout_id": UUID(workout["id"]),
    }


def prepare(coach, origin="additional"):
    client, db, actor, _ = coach
    with db.connect() as conn:
        assert conn.scalar(text("SELECT to_regclass('studio.scheduled_workouts')")), (
            "missing calendar occurrences"
        )
    owner = assignments.new_member(db, actor)
    noon = (datetime.now(UTC) + timedelta(days=8)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    with db.begin() as writer:
        writer.execute(
            text("""
            INSERT INTO studio.onboarding_profiles
            (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
            VALUES (:u,'{handstand}',2,45,'{1,3,7}')
        """),
            {"u": owner},
        )
    source = published(client, kind="assessment" if origin == "assessment" else "regular")
    values = {**source, "scheduled_for": noon.date(), "origin_kind": origin}
    if origin == "primary":
        client.app.state.settings = client.app.state.settings.model_copy(
            update={"training_write_ready": True, "weekly_human_review_ready": True}
        )
        response = client.post(
            assignments.path(owner),
            json=assignments.body({"version_id": str(source["program_version_id"])}),
        )
        assert response.status_code == 201
        values.update(user_program_id=UUID(response.json()["id"]), sequence_number=1)
    period = weeks.week(db, owner, noon)
    if origin == "assessment":
        with db.begin() as writer:
            assignment = writer.scalar(
                text("""
                INSERT INTO studio.user_programs
                (user_id,training_plan_id,program_version_id,assignment_role,assignment_source,
                 status,starts_on,timezone_snapshot,schedule_snapshot,assigned_by_user_id)
                VALUES (:u,:plan,:v,'assessment','coach','pending',:day,'Europe/Kyiv','{}',:actor)
                RETURNING id
            """),
                {
                    "u": owner,
                    "plan": period.training_plan_id,
                    "v": source["program_version_id"],
                    "day": noon.date(),
                    "actor": actor,
                },
            )
        values.update(user_program_id=assignment, sequence_number=1)
    if origin == "additional":
        values.update(request_id=uuid4())
    return db, owner, {**values, "training_week_id": period.id}, noon


def schedule(db, owner, values, barrier=None):
    from studio.planning.schedule import Slot, materialize

    with role_session(db, "studio_web", owner) as session:
        if barrier:
            barrier.wait(timeout=10)
        return materialize(session, Actor(owner), Slot(**values), ready=weeks.plans.READY)


def test_additional_without_fake_primary(coach):
    db, owner, values, _ = prepare(coach)
    event = schedule(db, owner, values)
    assert event.user_program_id is None and event.sequence_number is None
    assert (
        event.origin_kind == "additional" and event.user_id == owner and event.status == "planned"
    )
    assert event.program_workout_id == values["program_workout_id"]
    assert event.program_version_id == values["program_version_id"]
    with db.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM studio.user_programs WHERE user_id=:u"), {"u": owner}
        )
        assert (
            conn.scalar(
                text("SELECT target_minutes FROM studio.training_weeks WHERE id=:w"),
                {"w": values["training_week_id"]},
            )
            == 135
        )


@pytest.mark.parametrize("origin", ["primary", "assessment"])
def test_primary_assignment_source_matches(coach, origin):
    db, owner, values, _ = prepare(coach, origin)
    other = published(coach[0])
    for change in (
        other,
        {"program_workout_id": other["program_workout_id"]},
        {"user_program_id": uuid4()},
        {"origin_kind": "assessment" if origin == "primary" else "primary"},
    ):
        with pytest.raises(ResourceHidden):
            schedule(db, owner, {**values, **change})
    event = schedule(db, owner, values)
    assert event.origin_kind == origin and event.user_program_id == values["user_program_id"]
    with db.begin() as writer:
        with pytest.raises(IntegrityError), writer.begin_nested():
            writer.execute(
                text(
                    "UPDATE studio.scheduled_workouts SET program_version_id=:program_version_id,program_workout_id=:program_workout_id WHERE id=:id"
                ),
                {**other, "id": event.id},
            )
        with pytest.raises(IntegrityError), writer.begin_nested():
            writer.execute(
                text("UPDATE studio.scheduled_workouts SET user_program_id=NULL WHERE id=:id"),
                {"id": event.id},
            )


def test_no_fake_clock(coach):
    db, owner, values, noon = prepare(coach)
    first = schedule(db, owner, values)
    assert first.scheduled_for == noon.date() and first.scheduled_at is None
    second = schedule(db, owner, {**values, "request_id": uuid4(), "scheduled_at": noon})
    assert second.id != first.id and second.scheduled_at == noon
    for changes in (
        {"scheduled_at": noon.replace(hour=23)},
        {"scheduled_for": noon.date() + timedelta(days=7)},
    ):
        with pytest.raises(ResourceHidden):
            schedule(db, owner, {**values, **changes, "request_id": uuid4()})
    with pytest.raises(ValueError):
        schedule(db, owner, {**values, "scheduled_at": noon.replace(tzinfo=None)})


@pytest.mark.parametrize("origin", ["primary", "additional"])
def test_idempotent_generation(coach, origin):
    db, owner, values, noon = prepare(coach, origin)
    from studio.planning.schedule import SlotConflict

    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: schedule(db, owner, values, barrier), range(2)))
    assert a == b
    with pytest.raises(SlotConflict):
        schedule(db, owner, {**values, "scheduled_at": noon})
    with db.begin() as writer:
        assert (
            writer.scalar(
                text("SELECT count(*) FROM studio.scheduled_workouts WHERE user_id=:u"),
                {"u": owner},
            )
            == 1
        )
        writer.execute(
            text("UPDATE studio.scheduled_workouts SET status='completed' WHERE id=:id"),
            {"id": a.id},
        )
    restored = schedule(db, owner, values)
    assert restored.id == a.id and restored.status == "completed"
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:u"), {"u": owner}
        )
    with pytest.raises(SubscriptionRequired):
        schedule(db, owner, values)


def test_week_and_source_visibility(coach):
    db, owner, values, _ = prepare(coach)
    for changes in (
        {"training_week_id": uuid4()},
        published(coach[0], visibility="private"),
        published(coach[0], standalone=False),
        published(coach[0], kind="assessment"),
    ):
        with pytest.raises(ResourceHidden):
            schedule(db, owner, {**values, **changes})
    event = schedule(db, owner, values)
    with role_session(db, "studio_web", USER) as session:
        assert (
            session.scalar(
                text("SELECT id FROM studio.scheduled_workouts WHERE id=:id"), {"id": event.id}
            )
            is None
        )
    with role_session(db, "studio_web", owner) as session:
        for stmt in (
            "UPDATE studio.scheduled_workouts SET status='completed'",
            "DELETE FROM studio.scheduled_workouts",
            "INSERT INTO studio.scheduled_workouts DEFAULT VALUES",
        ):
            with pytest.raises(ProgrammingError), session.begin_nested():
                session.execute(text(stmt))


def test_atomic_calendar_rollback(coach):
    db, owner, values, _ = prepare(coach)
    from studio.planning.schedule import Slot, materialize

    with pytest.raises(ResourceHidden), role_session(db, "studio_web", owner) as session:
        for data in (values, {**values, "request_id": uuid4(), "program_workout_id": uuid4()}):
            materialize(session, Actor(owner), Slot(**data), ready=weeks.plans.READY)
    with db.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM studio.scheduled_workouts WHERE user_id=:u"), {"u": owner}
        )
