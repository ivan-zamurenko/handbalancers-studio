"""A guided session belongs to one member and a single scheduled workout."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.planning import test_member_today as today
from server.tests.support.actors import role_session

database_engine = today.database_engine
storage_db = today.storage_db
flow = today.flow
device = today.device
coach = today.coach


def enable(client, training=True):
    client.app.state.settings = client.app.state.settings.model_copy(
        update={"training_write_ready": training}
    )


def prepared(coach):
    client, db, user, source = today.own(coach)
    enable(client)
    return client, db, user, today.add(db, user, source, 0)


def url(slot):
    return f"/api/scheduled-workouts/{slot.id}/start"


def start(client, slot, key="start", revision=1):
    return client.post(
        url(slot), headers={"Idempotency-Key": key}, json={"expected_revision": revision}
    )


def counts(db, user):
    with db.connect() as c:
        return [
            c.scalar(text(f"SELECT count(*) FROM studio.{table} WHERE user_id=:u"), {"u": user})
            for table in ("training_sessions", "session_exercises")
        ]


def test_repeat_start_same_session(coach):
    client, db, user, slot = prepared(coach)
    first = start(client, slot)
    assert first.status_code == 201
    assert first.headers["cache-control"] == "no-store"
    assert first.json()["revision"] == first.json()["data_revision"] == 1
    assert start(client, slot).json() == first.json()
    assert start(client, slot, "second-device").json() == first.json()
    assert start(client, slot, revision=2).json()["error"]["code"] == "idempotency_mismatch"
    assert counts(db, user) == [1, 1]
    result = client.get(today.PLAN).json()
    assert result["next"]["status"] == "in_progress"
    assert result["next"]["revision"] == 2


def test_additional_source_supported(coach):
    client, db, user, slot = prepared(coach)
    response = start(client, slot)
    assert response.status_code == 201
    snapshot = response.json()["snapshot"]
    assert snapshot["scheduled_workout_id"] == str(slot.id)
    assert snapshot["program_version_id"] == str(slot.program_version_id)
    assert snapshot["program_workout_id"] == str(slot.program_workout_id)
    assert snapshot["user_program_id"] is None
    assert snapshot["titles"]["uk"] and snapshot["titles"]["en"]
    (item,) = snapshot["exercises"]
    assert UUID(item["session_exercise_id"]) and UUID(item["exercise_version_id"])
    assert item["tracking_kind"] == "reps" and item["units"]["rest"] == "ms"
    assert item["translations"]["uk"]["instructions"] and item["translations"]["en"]["title"]
    assert "approved_demo" not in response.text and "private_notes" not in response.text
    with db.connect() as c:
        target = c.execute(
            text("""SELECT id,reps_max,rest_ms FROM studio.program_set_targets
        WHERE program_exercise_id=:id"""),
            {"id": item["program_exercise_id"]},
        ).one()
        assert (
            c.scalar(
                text("SELECT count(*) FROM studio.user_programs WHERE user_id=:u"), {"u": user}
            )
            == 0
        )
    (t,) = item["targets"]
    assert (t["id"], t["reps_max"], t["rest_ms"]) == (
        str(target.id),
        target.reps_max,
        target.rest_ms,
    )


@pytest.mark.parametrize("paused", [True, False])
def test_one_active_session(coach, paused):
    client, db, user, slot = prepared(coach)
    other = today.add(
        db,
        user,
        {
            "program_version_id": slot.program_version_id,
            "program_workout_id": slot.program_workout_id,
        },
        1,
    )
    assert start(client, slot).status_code == 201
    if paused:
        with db.begin() as writer:
            writer.execute(
                text("UPDATE studio.training_sessions SET status='paused' WHERE user_id=:u"),
                {"u": user},
            )
    result = start(client, other, "another")
    assert result.status_code == 409 and result.json()["error"]["code"] == "active_session_exists"
    assert counts(db, user) == [1, 1]


def test_start_denied_inactive(coach):
    client, db, user, slot = prepared(coach)
    assert start(client, slot).status_code == 201
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"), {"u": user}
        )
    assert start(client, slot).status_code == 402
    assert start(client, slot, "retry").status_code == 402
    assert counts(db, user) == [1, 1]


def test_guarded_start(coach):
    client, db, user, slot = prepared(coach)
    assert client.post(url(slot), json={"expected_revision": 1}).status_code == 422
    assert (
        client.post(
            url(slot),
            headers={"Idempotency-Key": "k"},
            json={"expected_revision": 1, "user_id": str(user)},
        ).status_code
        == 422
    )
    assert (
        client.post(
            url(slot),
            headers={"Idempotency-Key": "k", "X-CSRF-Token": "wrong"},
            json={"expected_revision": 1},
        ).status_code
        == 403
    )
    enable(client, training=False)
    assert start(client, slot).status_code == 403
    enable(client)
    assert start(client, slot, revision=2).status_code == 409
    assert (
        client.post(
            f"/api/scheduled-workouts/{uuid4()}/start",
            headers={"Idempotency-Key": "k"},
            json={"expected_revision": 1},
        ).status_code
        == 404
    )
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.scheduled_workouts SET status='cancelled' WHERE id=:i"),
            {"i": slot.id},
        )
    assert start(client, slot).status_code == 409
    assert counts(db, user) == [0, 0]
    client.cookies.clear()
    assert start(client, slot).status_code == 401


def test_snapshot_immutable(coach):
    client, db, user, _ = coach
    source = today.slots.assignments.source
    pub = source.pub
    exercise = pub.t.p.published(client)
    source.workouts.identity.member(coach)
    with db.begin() as writer:
        writer.execute(
            text("""
            INSERT INTO studio.onboarding_profiles
            (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
            VALUES (:u,'{handstand}',2,30,'{1,3}')
        """),
            {"u": user},
        )
    enable(client)
    tree = source.workouts.identity.create(client)
    workout = source.workouts.add(client, tree, 1, standalone_allowed=True)
    for rev in [2, 5]:
        block = pub.t.p.blocks.add(client, workout, rev)
        item = pub.t.p.add(client, block, exercise, rev + 1)
        assert (
            pub.t.put(client, item, [{**pub.t.REPS, "reps_max": rev + 2}], rev + 2).status_code
            == 200
        )
    assert pub.publish(client, tree, 8).status_code == 201
    slot = today.add(
        db,
        user,
        {"program_version_id": UUID(tree["version_id"]), "program_workout_id": UUID(workout["id"])},
        0,
    )
    first = start(client, slot)
    assert first.status_code == 201
    items = first.json()["snapshot"]["exercises"]
    assert [i["position"] for i in items] == [1, 2]
    assert [i["targets"][0]["reps_max"] for i in items] == [4, 7]
    later = source.clone(client, tree).json()
    assert later["version_id"] != tree["version_id"]
    assert pub.publish(client, later, later["revision"], "publish-later").status_code == 201
    assert start(client, slot, "repeat").json() == first.json()
    with pytest.raises(DBAPIError), db.begin() as c:
        c.execute(
            text("UPDATE studio.session_exercises SET prescription_snapshot='{}' WHERE user_id=:u"),
            {"u": user},
        )
    with pytest.raises(DBAPIError), db.begin() as c:
        c.execute(text("DELETE FROM studio.session_exercises WHERE user_id=:u"), {"u": user})


def test_owner_only_no_direct_write(coach):
    client, db, user, slot = prepared(coach)
    assert start(client, slot).status_code == 201
    assert USER != user
    for table in ("training_sessions", "session_exercises"):
        for role, actor in [("studio_web", USER), ("studio_web", user)]:
            with role_session(db, role, actor) as reader:
                assert reader.scalar(text(f"SELECT count(*) FROM studio.{table}")) == int(
                    user == actor
                )
            with pytest.raises(DBAPIError), role_session(db, role, actor) as reader:
                reader.execute(text(f"DELETE FROM studio.{table}"))
        with pytest.raises(DBAPIError), role_session(db, "studio_worker", user) as reader:
            reader.execute(text(f"SELECT * FROM studio.{table}"))


@pytest.mark.parametrize("same_slot", [True, False])
def test_concurrent_devices(coach, same_slot):
    from studio.training.start import ActiveSession, begin

    _, db, user, slot = prepared(coach)
    other = (
        slot
        if same_slot
        else today.add(
            db,
            user,
            {
                "program_version_id": slot.program_version_id,
                "program_workout_id": slot.program_workout_id,
            },
            1,
        )
    )
    gate = Barrier(2)

    def run(record):
        try:
            with role_session(db, "studio_web", user) as session:
                gate.wait(timeout=10)
                return begin(session, Actor(user), record.id, 1, uuid4().hex, enabled=True)[
                    "session_id"
                ]
        except ActiveSession:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(run, [slot, other]))
    assert len(set(ids)) == (1 if same_slot else 2) and ids.count(None) == int(not same_slot)
    assert counts(db, user) == [1, 1]


def test_rollback_allows_retry(coach):
    from studio.training.start import begin

    client, db, user, slot = prepared(coach)
    with (
        pytest.raises(RuntimeError, match="abort"),
        role_session(db, "studio_web", user) as session,
    ):
        begin(session, Actor(user), slot.id, 1, "start", enabled=True)
        raise RuntimeError("abort")
    assert counts(db, user) == [0, 0]
    assert client.get(today.PLAN).json()["next"]["revision"] == 1
    assert start(client, slot).status_code == 201


def test_archived_exercise_before_start(coach):
    client, db, user, slot = prepared(coach)
    with db.begin() as writer:
        writer.execute(
            text("""
            UPDATE studio.exercises SET archived_at=now() WHERE id IN
              (SELECT exercise_id FROM studio.program_exercises WHERE program_version_id=:v)
        """),
            {"v": slot.program_version_id},
        )
    assert start(client, slot).status_code == 409
    assert counts(db, user) == [0, 0]


def test_coach_assigned_primary_starts_with_exact_assignment(coach):
    client, db, user, body = today.calendar.prepared(coach)
    preview = today.calendar.preview(client, user, body)
    saved = today.calendar.send(client, user, today.calendar.commit_data(body, preview))
    assert saved.status_code == 201
    with db.connect() as conn:
        slot = conn.execute(
            text(
                "SELECT id FROM studio.scheduled_workouts WHERE user_id=:u ORDER BY scheduled_for LIMIT 1"
            ),
            {"u": user},
        ).one()
    with role_session(db, "studio_web", user) as session:
        from studio.training.start import begin

        result = begin(session, Actor(user), slot.id, 1, "primary", enabled=True)
        assert result["snapshot"]["user_program_id"] == saved.json()["id"]
    today.slots.assignments.source.workouts.identity.support.subscribe(db, USER, "essential")
    with role_session(db, "studio_web", USER) as session:
        assert session.scalar(text("SELECT studio.start_guided(:id,1)"), {"id": slot.id}) is None


def test_role_rechecked_on_replay(coach):
    from studio.accounts import roles

    client, db, user, slot = prepared(coach)
    assert start(client, slot).status_code == 201
    with db.begin() as writer:
        roles.grant_coach(writer, coach[3], actor="operator")
    assert start(client, slot).status_code == 404
    assert start(client, slot, "different").status_code == 404
    assert counts(db, user) == [1, 1]


def test_catalogue_changed_during_command(coach):
    from studio.training.start import StartConflict, begin

    client, db, user, slot = prepared(coach)
    with pytest.raises(StartConflict), role_session(db, "studio_web", user) as session:
        with db.begin() as writer:
            writer.execute(
                text("""UPDATE studio.subscriptions SET current_period_start=clock_timestamp(),
                row_version=row_version+1 WHERE user_id=:u"""),
                {"u": user},
            )
        begin(session, Actor(user), slot.id, 1, "start", enabled=True)
    assert counts(db, user) == [0, 0]
    assert start(client, slot).status_code == 201
