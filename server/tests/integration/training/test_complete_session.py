"""One reviewed set of facts, one terminal occurrence, one immutable report."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from studio.shared.context import Actor

from server.tests.integration.training import test_record_sets as logs
from server.tests.support.actors import role_session

database_engine = logs.database_engine
storage_db = logs.storage_db
flow = logs.flow
device = logs.device
coach = logs.coach


def url(sid):
    return f"/api/sessions/{sid}/complete"


def finish(client, sid, revision, kind="full", key="finish", **kwargs):
    return client.post(
        url(sid),
        headers={"Idempotency-Key": key},
        json={"expected_revision": revision, "completion_kind": kind, **kwargs},
    )


def state(db, sid):
    with db.connect() as conn:
        return conn.execute(
            text("""SELECT h.status,s.status,h.data_revision,s.row_version,p.context_revision,
            (SELECT count(*) FROM studio.training_reports WHERE training_session_id=h.id),
            (SELECT count(*) FROM studio.session_time_segments WHERE training_session_id=h.id AND ended_at IS NULL)
            FROM studio.training_sessions h JOIN studio.scheduled_workouts s ON s.id=h.scheduled_workout_id
            JOIN studio.training_plans p ON p.id=h.training_plan_id WHERE h.id=:sid"""),
            {"sid": sid},
        ).one()


def ready(coach):
    client, db, user, sid, log, body = logs.running(coach)
    assert client.put(logs.path(sid, log), json={**body, "reps": 0}).status_code == 200
    return client, db, user, sid


def test_repeat_complete_one_effect(coach):
    client, db, user, sid = ready(coach)
    context = logs.state(db, user)[1]
    result = finish(client, sid, 2)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    payload = result.json()
    assert payload["session_id"] == sid and payload["version_number"] == 1
    assert payload["source_data_revision"] == 2
    assert payload["completion_kind"] == "full" and payload["status"] == "completed"
    assert payload["report_id"] and payload["active_ms"] > 0
    assert finish(client, sid, 2).json() == payload
    assert finish(client, sid, 2, key="second-device").json() == payload
    assert finish(client, sid, 2, "partial").json()["error"]["code"] == "idempotency_mismatch"
    assert finish(client, sid, 2, "partial", "changed").status_code == 409
    assert state(db, sid) == ("completed", "completed", 2, 3, context + 1, 1, 0)


def test_no_video_allowed_and_zero_does_not_meet_target(coach):
    client, db, _, sid = ready(coach)
    report = finish(client, sid, 2).json()
    assert report["technique_status"] == "unreviewed"
    assert not {"user_id", "private_notes", "score", "video_url"} & report.keys()
    assert report["counts"] == {
        "planned": 1,
        "completed": 1,
        "skipped": 0,
        "not_recorded": 0,
        "extra": 0,
        "met": 0,
    }
    (item,) = report["sets"]
    assert item["status"] == "completed" and item["reps"] == 0 and item["target_met"] is False
    assert item["duration_ms"] is None
    with db.connect() as c:
        assert (
            c.scalar(
                text("""SELECT floor(extract(epoch FROM sum(ended_at-started_at))*1000)
             FROM studio.session_time_segments WHERE training_session_id=:sid"""),
                {"sid": sid},
            )
            == report["active_ms"]
        )


def test_partial_not_full(coach):
    client, db, _, sid, log, body = logs.running(coach, "duration", split=True)
    assert (
        client.put(
            logs.path(sid, log), json={**body, "status": "skipped", "skip_reason": "test"}
        ).status_code
        == 200
    )
    assert finish(client, sid, 2).status_code == 409
    assert state(db, sid)[0] == "in_progress"
    r = finish(client, sid, 2, "partial", reason="Закінчу сьогодні раніше")
    assert r.status_code == 200
    data = r.json()
    assert data["completion_kind"] == "partial"
    assert data["counts"] == {
        "planned": 2,
        "completed": 0,
        "skipped": 1,
        "not_recorded": 1,
        "extra": 0,
        "met": 0,
    }
    left, right = data["sets"]
    assert left["side"] == "left" and left["status"] == "skipped" and left["target_met"] is None
    assert (
        right["side"] == "right" and right["status"] == "not_recorded" and right["log_id"] is None
    )
    assert left["duration_ms"] is right["duration_ms"] is None
    with db.connect() as c:
        assert (
            c.scalar(
                text("SELECT count(*) FROM studio.set_logs WHERE session_exercise_id=:e"),
                {"e": body["session_exercise_id"]},
            )
            == 1
        )


def test_extra_cannot_replace_required_and_paused_time_is_frozen(coach):
    client, db, _, sid, log, body = logs.running(coach)
    extra = {**body, "target_set_id": None, "set_number": 2, "reps": 42}
    assert client.put(logs.path(sid, log), json=extra).status_code == 200
    assert finish(client, sid, 2).status_code == 409
    pause = client.post(f"/api/sessions/{sid}/pause", json={"expected_revision": 1}).json()
    report = finish(client, sid, 3, "partial").json()
    assert report["counts"]["extra"] == 1 and report["counts"]["not_recorded"] == 1
    assert report["counts"]["completed"] == 0 and report["active_ms"] == pause["active_ms"]
    assert report["sets"][1]["target_met"] is None and report["sets"][1]["reps"] == 42
    assert state(db, sid)[0] == "completed"


def test_expected_data_revision(coach):
    client, db, _, sid, log, body = logs.running(coach, "reps_load")
    assert (
        client.put(
            logs.path(sid, log), json={**body, "reps": 100, "load_kg": "2.750001"}
        ).status_code
        == 200
    )
    before = state(db, sid)
    assert finish(client, sid, 1, "partial").status_code == 409
    assert state(db, sid) == before
    payload = finish(client, sid, 2).json()
    assert payload["counts"]["met"] == 1
    assert payload["sets"][0]["load_kg"] == "2.750001"
    assert (
        client.put(
            logs.path(sid, log), json={**body, "expected_revision": 1, "reps": 2, "load_kg": "1"}
        ).status_code
        == 409
    )


def test_transaction_rollback(coach):
    from studio.training.complete import Completion, finish_session

    client, db, user, sid = ready(coach)
    before = state(db, sid)
    with pytest.raises(DBAPIError) as failure, Session(db) as tx, tx.begin():
        tx.execute(
            text("""CREATE FUNCTION pg_temp.stop_report() RETURNS trigger LANGUAGE plpgsql
             AS $$ BEGIN RAISE EXCEPTION 'report rejected' USING ERRCODE='P0001'; END $$""")
        )
        tx.execute(
            text("""CREATE TRIGGER stop_report BEFORE INSERT ON studio.training_reports
              FOR EACH ROW EXECUTE FUNCTION pg_temp.stop_report()""")
        )
        tx.execute(text("SET LOCAL ROLE studio_web"))
        tx.execute(text("SELECT set_config('studio.user_id',:member,true)"), {"member": str(user)})
        finish_session(
            tx,
            Actor(user),
            UUID(sid),
            Completion(expected_revision=2, completion_kind="full"),
            "finish",
            enabled=True,
        )
    assert failure.value.orig.sqlstate == "P0001"
    assert state(db, sid) == before
    assert finish(client, sid, 2).status_code == 200


def test_two_devices_create_one_report(coach):
    from studio.training.complete import Completion, finish_session

    _, db, user, sid = ready(coach)
    barrier = Barrier(2)

    def run(key):
        with role_session(db, "studio_web", user) as session:
            barrier.wait(timeout=10)
            return finish_session(
                session,
                Actor(user),
                UUID(sid),
                Completion(expected_revision=2, completion_kind="full"),
                key,
                enabled=True,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(run, ["first", "second"])
    assert a == b
    assert state(db, sid)[-2:] == (1, 0)


def test_owner_access_and_frozen_report(coach):
    client, db, user, sid = ready(coach)
    args = {"completion_kind": "full", "expected_revision": 2}
    assert client.post(url(sid), json=args).status_code == 422
    assert (
        client.post(
            url(sid), json=args, headers={"Idempotency-Key": "x", "X-CSRF-Token": "wrong"}
        ).status_code
        == 403
    )
    assert finish(client, sid, 2, score=99).status_code == 422
    assert finish(client, uuid4(), 2).status_code == 404
    logs.sessions.enable(client, False)
    assert finish(client, sid, 2).status_code == 403
    logs.sessions.enable(client)
    report = finish(client, sid, 2).json()
    for role, uid, n in [("studio_web", logs.sessions.USER, 0), ("studio_web", user, 1)]:
        with role_session(db, role, uid) as reader:
            assert (
                reader.scalar(
                    text("SELECT count(*) FROM studio.training_reports WHERE id=:r"),
                    {"r": report["report_id"]},
                )
                == n
            )
    for sql in [
        "UPDATE studio.training_reports SET payload='{}'",
        "DELETE FROM studio.training_reports",
    ]:
        with pytest.raises(DBAPIError), db.begin() as writer:
            writer.execute(text(sql + " WHERE id=:r"), {"r": report["report_id"]})
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"), {"u": user}
        )
    assert finish(client, sid, 2).status_code == 402
    client.cookies.clear()
    assert finish(client, sid, 2).status_code == 401


def test_complete_does_not_count_background_gap(coach):
    client, db, _, slot = logs.sessions.prepared(coach)
    with db.begin() as writer:
        sid = writer.scalar(
            text("""INSERT INTO studio.training_sessions
            (user_id,training_plan_id,scheduled_workout_id,program_version_id,user_program_id,
             source,status,started_at,performed_on,timezone_snapshot,workout_snapshot)
            SELECT user_id,training_plan_id,id,program_version_id,user_program_id,'guided',
            'in_progress',clock_timestamp()-interval '2 hours',current_date,'UTC',
            jsonb_build_object('program_workout_id',program_workout_id)
            FROM studio.scheduled_workouts WHERE id=:slot RETURNING id"""),
            {"slot": slot.id},
        )
        writer.execute(
            text("""UPDATE studio.scheduled_workouts SET status='in_progress'
             WHERE id=:slot"""),
            {"slot": slot.id},
        )
    before = state(db, sid)
    assert finish(client, sid, 1, "partial").json()["error"]["code"] == "time_confirmation_required"
    assert state(db, sid) == before


@pytest.mark.parametrize("kind", ["full", "partial"])
def test_finish_during_edit_is_serialized(coach, kind):
    from studio.training.complete import Completion, Conflict, finish_session
    from studio.training.set_logs import Conflict as SetConflict
    from studio.training.set_logs import Record, save

    client, db, user, sid, log, body = logs.running(coach)
    if kind == "full":
        assert client.put(logs.path(sid, log), json={**body, "reps": 0}).status_code == 200
    updated = int(kind == "full")
    barrier = Barrier(2)

    def run(op):
        try:
            with role_session(db, "studio_web", user) as session:
                barrier.wait(timeout=10)
                if op == "edit":
                    record = Record(**{**body, "expected_revision": updated, "reps": 2})
                    save(session, Actor(user), UUID(sid), UUID(log), record, enabled=True)
                else:
                    finish_session(
                        session,
                        Actor(user),
                        UUID(sid),
                        Completion(expected_revision=1 + updated, completion_kind=kind),
                        "finish",
                        enabled=True,
                    )
                return op
        except (Conflict, SetConflict):
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, ["edit", "finish"]))
    assert outcomes.count("conflict") == 1
    if "finish" in outcomes:
        assert state(db, sid)[0] == "completed"
        assert finish(client, sid, 1 + updated, kind).json()["sets"][0]["reps"] == (
            0 if updated else None
        )
    else:
        assert state(db, sid)[0] == "in_progress"
        assert finish(client, sid, 2 + updated).json()["sets"][0]["reps"] == 2
