"""Member set logging against immutable targets on real PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from studio.shared.context import Actor

from server.tests.integration.planning import test_member_today as today
from server.tests.integration.training import test_session_start as sessions
from server.tests.support.actors import role_session

database_engine = sessions.database_engine
storage_db = sessions.storage_db
flow = sessions.flow
device = sessions.device
coach = sessions.coach


def running(coach, kind="reps", *, split=False):
    if kind == "reps":
        client, db, user, slot = sessions.prepared(coach)
    else:
        client, db, user, _ = coach
        source = today.slots.assignments.source
        pub = source.pub
        catalog = pub.t.p.catalog
        draft = catalog.setup.create(client, {**catalog.setup.DRAFT, "tracking_kind": kind})
        ex = catalog.publish(client, draft, uuid4().hex).json()
        training = source.workouts.identity.create(client, visibility="catalog")
        workout = source.workouts.add(client, training, 1, standalone_allowed=True)
        block = pub.t.p.blocks.add(client, workout, 2)
        result = client.post(
            pub.t.p.url(block),
            json={
                "exercise_id": draft["id"],
                "exercise_version_id": ex["id"],
                "expected_revision": 3,
                "side_mode": "per_side" if split else "none",
            },
        )
        assert result.status_code == 201
        target = pub.t.HOLD if kind == "duration" else {**pub.t.REPS, "load_kg": "2.75"}
        targets = [{**target, "side": s} for s in ("left", "right")] if split else [target]
        assert pub.t.put(client, result.json(), targets).status_code == 200
        assert pub.publish(client, training).status_code == 201
        source.workouts.identity.member(coach)
        sessions.enable(client)
        with db.begin() as writer:
            writer.execute(
                text("""INSERT INTO studio.onboarding_profiles
                (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
                VALUES (:u,'{handstand}',2,30,'{1,3}')"""),
                {"u": user},
            )
        slot = today.add(
            db,
            user,
            {
                "program_workout_id": UUID(workout["id"]),
                "program_version_id": UUID(training["version_id"]),
            },
            0,
        )
    response = sessions.start(client, slot)
    assert response.status_code == 201
    result = response.json()
    exercise = result["snapshot"]["exercises"][0]
    target = exercise["targets"][0]
    return (
        client,
        db,
        user,
        result["session_id"],
        str(uuid4()),
        {
            "session_exercise_id": exercise["session_exercise_id"],
            "target_set_id": target["id"],
            "set_number": 1,
            "side": target["side"],
            "status": "completed",
            "expected_revision": 0,
        },
    )


def path(session, log):
    return f"/api/sessions/{session}/set-logs/{log}"


def state(db, user):
    with db.connect() as c:
        return c.execute(
            text("""SELECT h.data_revision,p.context_revision,
            (SELECT count(*) FROM studio.set_logs WHERE user_id=:u) FROM studio.training_sessions h
            JOIN studio.training_plans p ON p.id=h.training_plan_id WHERE h.user_id=:u"""),
            {"u": user},
        ).one()


def test_retry_same_log_no_duplicate(coach):
    client, db, user, sid, log, body = running(coach)
    data, context, count = state(db, user)
    assert count == 0
    url = path(sid, log)
    r = client.put(url, json={**body, "reps": 1})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    assert (
        r.json()["id"] == log
        and r.json()["revision"] == 1
        and r.json()["data_revision"] == data + 1
    )
    assert r.json()["reps"] == 1 and "user_id" not in r.json()
    assert client.put(url, json={**body, "reps": 1}).json() == r.json()
    assert client.put(path(sid, uuid4()), json={**body, "reps": 1}).status_code == 409
    assert state(db, user) == (data + 1, context + 1, 1)


def test_stale_revision_409(coach):
    client, db, user, sid, log, body = running(coach)
    url = path(sid, log)
    assert client.put(url, json={**body, "reps": 1}).status_code == 200
    update = {**body, "reps": 2, "expected_revision": 1}
    revised = client.put(url, json=update)
    assert revised.status_code == 200 and revised.json()["revision"] == 2
    assert client.put(url, json=update).json() == revised.json()
    assert client.put(url, json={**update, "reps": 3}).status_code == 409
    assert client.put(url, json={**body, "reps": 1}).status_code == 409
    assert state(db, user)[0] == 3


def test_missing_zero_skip_distinct(coach):
    client, db, user, sid, log, body = running(coach, "duration")
    url = path(sid, log)
    for wrong in [
        {},
        {"duration_ms": -1},
        {"duration_ms": 1.2},
        {"reps": 0},
        {"duration_ms": True},
        {"duration_ms": 0, "status": "skipped"},
        {"duration_ms": 0, "skip_reason": "test"},
    ]:
        assert client.put(url, json={**body, **wrong}).status_code == 422
    assert state(db, user)[2] == 0
    zero = client.put(url, json={**body, "duration_ms": 0})
    assert zero.status_code == 200 and zero.json()["duration_ms"] == 0
    skipped = client.put(
        url, json={**body, "status": "skipped", "skip_reason": "Пропускаю", "expected_revision": 1}
    )
    assert skipped.status_code == 200 and skipped.json()["duration_ms"] is None
    assert skipped.json()["status"] == "skipped" and skipped.json()["skip_reason"] == "Пропускаю"
    with db.connect() as conn:
        assert conn.execute(
            text("SELECT status,reps,duration_ms,load_kg FROM studio.set_logs WHERE id=:i"),
            {"i": log},
        ).one() == ("skipped", None, None, None)


def test_decimal_load_keeps_exact_weight(coach):
    client, _, _, sid, log, body = running(coach, "reps_load")
    url = path(sid, log)
    assert client.put(url, json={**body, "reps": 3}).status_code == 422
    assert client.put(url, json={**body, "load_kg": "2.5"}).status_code == 422
    r = client.put(url, json={**body, "reps": 0, "load_kg": "2.725"})
    assert r.status_code == 200 and r.json()["load_kg"] == "2.725" and r.json()["reps"] == 0


def test_foreign_target_denied_and_extra_not_a_substitute(coach):
    client, db, user, sid, log, body = running(coach)
    url = path(sid, log)
    for wrong in [
        {"side": "left"},
        {"set_number": 2},
        {"target_set_id": None},
        {"target_set_id": str(uuid4())},
        {"tracking_kind": "reps"},
    ]:
        assert client.put(url, json={**body, "reps": 3, **wrong}).status_code == 422
    assert (
        client.put(url, json={**body, "reps": 1, "session_exercise_id": str(uuid4())}).status_code
        == 404
    )
    assert client.put(path(uuid4(), log), json={**body, "reps": 1}).status_code == 404
    assert state(db, user)[2] == 0
    extra = client.put(url, json={**body, "reps": 1, "target_set_id": None, "set_number": 2})
    assert extra.status_code == 200 and extra.json()["target_set_id"] is None
    assert client.put(url, json={**body, "reps": 1, "expected_revision": 1}).status_code == 409
    assert client.put(path(sid, uuid4()), json={**body, "reps": 1}).status_code == 200
    assert state(db, user)[2] == 2


@pytest.mark.parametrize("status", ["completed", "abandoned", "paused"])
def test_completed_ordinary_edit_denied(coach, status):
    client, db, user, sid, log, body = running(coach)
    url = path(sid, log)
    assert client.put(url, json={**body, "reps": 1}).status_code == 200
    before = state(db, user)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_sessions SET status=:s WHERE id=:id"),
            {"s": status, "id": sid},
        )
    assert client.put(url, json={**body, "reps": 2, "expected_revision": 1}).status_code == 409
    assert state(db, user) == before


def test_paid_recheck_and_isolation(coach):
    client, db, user, sid, log, body = running(coach)
    url = path(sid, log)
    payload = {**body, "reps": 2}
    assert client.put(url, json=payload, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    sessions.enable(client, False)
    assert client.put(url, json=payload).status_code == 403
    sessions.enable(client)
    assert client.put(url, json=payload).status_code == 200
    with role_session(db, "studio_web", sessions.USER) as reader:
        assert reader.scalar(text("SELECT count(*) FROM studio.set_logs")) == 0
    for role in ["studio_web", "studio_worker"]:
        with pytest.raises(DBAPIError), role_session(db, role, user) as reader:
            reader.execute(text("DELETE FROM studio.set_logs"))
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"), {"u": user}
        )
    assert client.put(url, json=payload).status_code == 402
    assert client.put(url, json={**payload, "expected_revision": 1, "reps": 3}).status_code == 402
    client.cookies.clear()
    assert client.put(url, json=payload).status_code == 401


def test_two_devices_cannot_overwrite_and_rollback(coach):
    from studio.training.set_logs import Conflict, Record, save

    _, db, user, sid, log, body = running(coach)
    before = state(db, user)

    def write(session, reps):
        return save(
            session, Actor(user), UUID(sid), UUID(log), Record(**body, reps=reps), enabled=True
        )

    with pytest.raises(RuntimeError, match="stop"), role_session(db, "studio_web", user) as session:
        write(session, 0)
        raise RuntimeError("stop")
    assert state(db, user) == before
    barrier = Barrier(2)

    def run(reps):
        try:
            with role_session(db, "studio_web", user) as session:
                barrier.wait(timeout=10)
                return write(session, reps)["revision"]
        except Conflict:
            return 0

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(run, [0, 3])) == [0, 1]
    assert state(db, user) == (before[0] + 1, before[1] + 1, 1)


def test_left_right_same_number_and_direct_target_guard(coach):
    client, db, user, sid, log, body = running(coach, "duration", split=True)
    with db.connect() as c:
        targets = c.scalar(
            text("""SELECT prescription_snapshot->'targets'
        FROM studio.session_exercises WHERE id=:e"""),
            {"e": body["session_exercise_id"]},
        )
    left, right = targets
    assert (left["side"], right["side"]) == ("left", "right")
    wrong = {**body, "duration_ms": 900, "side": "right"}
    assert client.put(path(sid, log), json=wrong).status_code == 422
    with pytest.raises(DBAPIError) as error, role_session(db, "studio_web", user) as session:
        session.execute(
            text("""SELECT studio.record_set(:s,:l,:e,:t,1,'right','completed',
                  NULL,900,NULL,NULL,0)"""),
            {"s": sid, "l": log, "e": body["session_exercise_id"], "t": left["id"]},
        )
    assert error.value.orig.sqlstate == "23514"
    assert state(db, user)[2] == 0
    assert client.put(path(sid, log), json={**body, "duration_ms": 0}).status_code == 200
    assert (
        client.put(path(sid, uuid4()), json={**wrong, "target_set_id": right["id"]}).status_code
        == 200
    )
    with db.connect() as c:
        assert c.execute(
            text("""SELECT side,duration_ms FROM studio.set_logs
            WHERE session_exercise_id=:e ORDER BY side"""),
            {"e": body["session_exercise_id"]},
        ).all() == [("left", 0), ("right", 900)]


def test_fractional_weight_requires_lossless_decimal_text(coach):
    import json

    client, _, _, sid, log, body = running(coach, "reps_load")
    url = path(sid, log)
    precise = "0.1234567890123456789"
    raw = json.dumps({**body, "reps": 1, "load_kg": precise}).replace('"' + precise + '"', precise)
    bad = client.put(url, headers={"content-type": "application/json"}, content=raw)
    assert bad.status_code == 422
    saved = client.put(url, json={**body, "reps": 1, "load_kg": precise})
    assert saved.status_code == 200 and saved.json()["load_kg"] == precise
    zero = client.put(url, json={**body, "reps": 1, "load_kg": 0, "expected_revision": 1})
    assert zero.status_code == 200 and zero.json()["load_kg"] == "0"


def test_foreign_log_id_is_hidden(coach):
    from studio.training.set_logs import Record, save
    from studio.training.start import begin

    client, db, user, sid, log, body = running(coach)
    other = sessions.USER
    today.slots.assignments.source.workouts.identity.support.subscribe(db, other, "essential")
    with db.begin() as writer:
        writer.execute(
            text("""INSERT INTO studio.onboarding_profiles
            (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
            VALUES (:u,'{handstand}',2,30,'{1,3}')"""),
            {"u": other},
        )
        source = (
            writer.execute(
                text("""SELECT program_version_id, program_workout_id
            FROM studio.scheduled_workouts WHERE user_id=:u"""),
                {"u": user},
            )
            .mappings()
            .one()
        )
    slot = today.add(db, other, dict(source), 0)
    with role_session(db, "studio_web", other) as session:
        own = begin(session, Actor(other), slot.id, 1, "other", enabled=True)
        exercise = own["snapshot"]["exercises"][0]
        record = Record(
            **{**body, "session_exercise_id": exercise["session_exercise_id"], "reps": 4}
        )
        save(session, Actor(other), own["session_id"], UUID(log), record, enabled=True)
    assert client.put(path(sid, log), json={**body, "reps": 1}).status_code == 404
    assert state(db, user)[2] == 0 and state(db, other)[2] == 1
