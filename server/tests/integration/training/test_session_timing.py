"""Clock commands use the server and serialize through the authenticated member."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from studio.shared.context import Actor

from server.tests.integration.training import test_record_sets as logs
from server.tests.support.actors import role_session

MILLISECOND = timedelta(milliseconds=1)
ZERO = timedelta()

database_engine = logs.database_engine
storage_db = logs.storage_db
flow = logs.flow
device = logs.device
coach = logs.coach


def command(client, sid, op, revision, **kwargs):
    return client.post(f"/api/sessions/{sid}/{op}", json={"expected_revision": revision, **kwargs})


def segments(db, sid):
    with db.connect() as conn:
        return conn.execute(
            text("""SELECT started_at,confirmed_at,ended_at FROM studio.session_time_segments
              WHERE training_session_id=:id ORDER BY started_at, revision"""),
            {"id": sid},
        ).all()


def test_pause_closes_segment(coach):
    client, db, user, sid, log, body = logs.running(coach)
    before = logs.state(db, user)
    paused = command(client, sid, "pause", 1)
    assert paused.status_code == 200 and paused.headers["cache-control"] == "no-store"
    reply = paused.json()
    assert reply["status"] == "paused" and reply["revision"] == reply["data_revision"] == 2
    assert "user_id" not in reply
    (segment,) = segments(db, sid)
    assert segment.ended_at == segment.confirmed_at > segment.started_at
    assert reply["active_ms"] == (segment.ended_at - segment.started_at) // MILLISECOND
    assert command(client, sid, "pause", 1).json() == reply
    assert command(client, sid, "pause", 2).status_code == 409
    assert client.put(logs.path(sid, log), json={**body, "reps": 3}).status_code == 409
    assert logs.state(db, user) == (before[0] + 1, before[1] + 1, 0)


def test_resume_idempotent(coach):
    client, db, _, sid, *_ = logs.running(coach)
    assert command(client, sid, "resume", 1).status_code == 409
    pause = command(client, sid, "pause", 1).json()
    resume = command(client, sid, "resume", 2)
    assert resume.status_code == 200
    reply = resume.json()
    assert reply["status"] == "in_progress" and reply["revision"] == 3
    assert reply["active_ms"] == pause["active_ms"]
    assert command(client, sid, "resume", 2).json() == reply
    assert command(client, sid, "pause", 1).status_code == 409
    first, second = segments(db, sid)
    assert second.ended_at is None and second.started_at > first.ended_at
    check = command(client, sid, "reconcile-time", 3, choice="check")
    assert check.status_code == 200 and check.json()["revision"] == 4
    final = command(client, sid, "pause", 4).json()
    assert (
        final["active_ms"]
        == sum((s.ended_at - s.started_at for s in segments(db, sid)), start=ZERO) // MILLISECOND
    )


def test_no_negative_overlap(coach):
    client, db, user, sid, *_ = logs.running(coach)
    (first,) = segments(db, sid)
    assert first.started_at == first.confirmed_at and first.ended_at is None
    for start, stop in [(1, 0), (1, 3)]:
        with pytest.raises(DBAPIError) as err, db.begin() as writer:
            writer.execute(
                text("""INSERT INTO studio.session_time_segments
               (training_session_id,user_id,started_at,confirmed_at,ended_at,revision,action)
               VALUES (:s,:u,:a,:b,:b,4,'pause')"""),
                {
                    "s": sid,
                    "u": user,
                    "a": first.started_at + start * MILLISECOND,
                    "b": first.started_at + stop * MILLISECOND,
                },
            )
        assert err.value.orig.sqlstate == "23514"
    assert command(client, sid, "pause", 1).status_code == 200
    with pytest.raises(DBAPIError) as invalid, db.begin() as writer:
        writer.execute(
            text("""INSERT INTO studio.session_time_segments
            (training_session_id,user_id,started_at,confirmed_at,ended_at,revision,action)
            VALUES (:s,:u,now(),now()-interval '1 second',now()-interval '1 second',5,'pause')"""),
            {"s": sid, "u": user},
        )
    assert invalid.value.orig.diag.constraint_name == "ck_segment_order"
    with pytest.raises(DBAPIError), db.begin() as writer:
        writer.execute(
            text("DELETE FROM studio.session_time_segments WHERE training_session_id=:s"),
            {"s": sid},
        )


@pytest.mark.parametrize("choice", ["include", "exclude"])
def test_background_gap_requires_confirmation(coach, choice):
    client, db, _, slot = logs.sessions.prepared(coach)
    # Backdate the fixture when it is inserted. No frozen client clock or sleeps.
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
    offers = []
    for op, opts in [("pause", {}), ("reconcile-time", {"choice": "check"})]:
        gap = command(client, sid, op, 1, **opts)
        assert (
            gap.status_code == 409 and gap.json()["error"]["code"] == "time_confirmation_required"
        )
        assert gap.json()["error"]["field_errors"][0]["gap_ms"] >= 7_200_000
        offers.append(gap.json()["error"]["field_errors"][0]["gap_ms"])
    assert offers[0] == offers[1]
    (initial,) = segments(db, sid)
    assert initial.started_at == initial.confirmed_at and initial.ended_at is None
    result = command(client, sid, "reconcile-time", 1, choice=choice)
    assert result.status_code == 200 and result.json()["revision"] == 2
    assert command(client, sid, "reconcile-time", 1, choice=choice).json() == result.json()
    other = "include" if choice == "exclude" else "exclude"
    assert command(client, sid, "reconcile-time", 1, choice=other).status_code == 409
    current = segments(db, sid)
    assert len(current) == 2 and current[1].started_at > current[0].ended_at
    assert result.json()["active_ms"] == (offers[0] if choice == "include" else 0)
    assert result.json()["active_ms"] == (current[0].ended_at - initial.started_at) // MILLISECOND
    assert command(client, sid, "pause", 2).status_code == 200


@pytest.mark.parametrize("status", ["paused", "completed", "abandoned"])
def test_parent_state_closes_open_segment_without_granting_time(coach, status):
    client, db, _, sid, *_ = logs.running(coach)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_sessions SET status=:status WHERE id=:sid"),
            {"sid": sid, "status": status},
        )
    (segment,) = segments(db, sid)
    assert segment.ended_at == segment.started_at
    assert command(client, sid, "resume", 1).status_code == (200 if status == "paused" else 409)


def test_time_authorization_and_closed_history(coach):
    client, db, user, sid, *_ = logs.running(coach)
    assert command(client, sid, "pause", True).status_code == 422
    assert command(client, sid, "resume", 1, elapsed_ms=36000000).status_code == 422
    assert command(client, sid, "reconcile-time", 1).status_code == 422
    assert command(client, sid, "reconcile-time", 1, choice="include").status_code == 409
    assert command(client, uuid4(), "pause", 1).status_code == 404
    assert (
        client.post(
            f"/api/sessions/{sid}/pause",
            json={"expected_revision": 1},
            headers={"X-CSRF-Token": "wrong"},
        ).status_code
        == 403
    )
    logs.sessions.enable(client, False)
    assert command(client, sid, "pause", 1).status_code == 403
    logs.sessions.enable(client)
    with role_session(db, "studio_web", logs.sessions.USER) as reader:
        assert reader.scalar(text("SELECT count(*) FROM studio.session_time_segments")) == 0
        assert reader.scalar(text("SELECT studio.time_session(:s,'pause',1)"), {"s": sid}) is None
    for role in ["studio_web", "studio_worker"]:
        with pytest.raises(DBAPIError), role_session(db, role, user) as reader:
            reader.execute(text("UPDATE studio.session_time_segments SET ended_at=now()"))
    assert command(client, sid, "pause", 1).status_code == 200
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_sessions SET status='completed' WHERE id=:s"), {"s": sid}
        )
    assert command(client, sid, "resume", 2).status_code == 409
    assert command(client, sid, "pause", 1).status_code == 409


def test_paid_rechecked_on_replay(coach):
    client, db, user, sid, *_ = logs.running(coach)
    assert command(client, sid, "pause", 1).status_code == 200
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"), {"u": user}
        )
    assert command(client, sid, "pause", 1).status_code == 402
    assert command(client, sid, "resume", 2).status_code == 402
    assert segments(db, sid)[0].ended_at is not None
    client.cookies.clear()
    assert command(client, sid, "resume", 2).status_code == 401


def test_two_resumes_and_rollback(coach):
    from studio.training.timing import change

    client, db, user, sid, *_ = logs.running(coach)
    assert command(client, sid, "pause", 1).status_code == 200

    def resume(session):
        return change(session, Actor(user), UUID(sid), "resume", 2, enabled=True)

    with pytest.raises(RuntimeError, match="stop"), role_session(db, "studio_web", user) as session:
        resume(session)
        raise RuntimeError("stop")
    assert len(segments(db, sid)) == 1
    barrier = Barrier(2)

    def run(_):
        with role_session(db, "studio_web", user) as session:
            barrier.wait(timeout=10)
            return resume(session)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(run, range(2))
    assert a == b and a["revision"] == 3
    assert len(segments(db, sid)) == 2 and segments(db, sid)[1].ended_at is None
