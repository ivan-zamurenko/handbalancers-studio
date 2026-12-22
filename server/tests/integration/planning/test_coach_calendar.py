"""Real actor, RLS, version and calendar boundaries on isolated PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from server.tests.integration.planning import test_primary_assignment as primary
from server.tests.support.actors import role_session

database_engine = primary.database_engine
storage_db = primary.storage_db
flow = primary.flow
device = primary.device
coach = primary.coach


def prepared(coach, *, profile=True, plan="pro"):
    client, db, member, tree = primary.prepare(coach, plan)
    if profile:
        with db.begin() as writer:
            writer.execute(
                text("""
                INSERT INTO studio.onboarding_profiles
                (user_id,goal_codes,self_reported_level,session_minutes,weekdays,time_of_day)
                VALUES (:u,'{handstand}',2,45,'{1,3,7}','morning')
            """),
                {"u": member},
            )
    today = datetime.now(UTC).date()
    sunday = today + timedelta(days=14 - today.isoweekday())
    return (
        client,
        db,
        member,
        {
            "action": "preview",
            "starts_on": sunday.isoformat(),
            "program_version_id": tree["version_id"],
        },
    )


def preview(client, member, data):
    r = client.post(primary.path(member), json=data)
    assert r.status_code == 200, "coach calendar preview is missing"
    assert r.headers["cache-control"] == "no-store"
    return r.json()


def commit_data(data, proposed):
    return {**data, "action": "confirm", "preview_token": proposed["preview_token"]}


def send(client, member, body, key=None):
    return client.post(
        primary.path(member), json=body, headers={"Idempotency-Key": key or uuid4().hex}
    )


def counts(db, member):
    with db.connect() as conn:
        return [
            conn.scalar(
                text(f"SELECT count(*) FROM studio.{table} WHERE user_id=:u"), {"u": member}
            )
            for table in ("training_plans", "user_programs", "training_weeks", "scheduled_workouts")
        ]


def test_preview_before_confirmation(coach):
    client, db, member, data = prepared(coach)
    initial = preview(client, member, data)
    assert initial["available_weekdays"] == [1, 3, 7]
    assert initial["version_number"] == 1 and initial["timezone"] == "Europe/Kyiv"
    assert initial["cancel"] == []
    day = date.fromisoformat(data["starts_on"])
    assert [r["scheduled_for"] for r in initial["create"]] == [
        day.isoformat(),
        (day + timedelta(days=7)).isoformat(),
    ]
    chosen = preview(client, member, {**data, "weekdays": [3]})
    assert [r["scheduled_for"] for r in chosen["create"]] == [
        (day + timedelta(days=n)).isoformat() for n in (3, 10)
    ]
    assert all(r["titles"]["uk"] and r["titles"]["en"] for r in chosen["create"])
    assert counts(db, member) == [0, 0, 0, 0]
    for days in [[2], [1, 1], [], [True], [8]]:
        assert send(client, member, {**data, "weekdays": days}).status_code == 422
    assert send(client, member, {**data, "starts_on": "2000-01-01"}).status_code == 422
    assert send(client, member, {**data, "create": initial["create"]}).status_code == 422
    assert send(client, member, {**data, "action": "confirm"}).status_code == 422
    assert counts(db, member) == [0, 0, 0, 0]


def test_calendar_commit(coach):
    client, db, member, data = prepared(coach)
    data["weekdays"] = [1]
    proposal = preview(client, member, data)
    payload = commit_data(data, proposal)
    assert client.post(primary.path(member), json=payload).status_code == 422
    assert send(client, member, {**payload, "weekdays": [3]}).status_code == 409
    assert counts(db, member) == [0, 0, 0, 0]
    response = send(client, member, payload)
    assert response.status_code == 201
    assert counts(db, member) == [1, 1, 2, 2]
    with role_session(db, "studio_web", member) as web:
        rows = web.execute(
            text("""
        SELECT s.user_program_id,s.scheduled_for,s.scheduled_at,s.sequence_number,
               s.program_workout_id,w.target_minutes,w.starts_on,a.schedule_snapshot,p.context_revision
        FROM studio.scheduled_workouts s JOIN studio.training_weeks w ON w.id=s.training_week_id
        JOIN studio.user_programs a ON a.id=s.user_program_id
        JOIN studio.training_plans p ON p.id=a.training_plan_id ORDER BY s.sequence_number
        """)
        ).all()
        assert len(rows) == 2
        for seq, (r, item) in enumerate(zip(rows, proposal["create"], strict=True), start=1):
            assert (r.sequence_number, r.user_program_id, r.program_workout_id) == (
                seq,
                UUID(response.json()["id"]),
                UUID(item["program_workout_id"]),
            )
            assert r.scheduled_at is None and r.scheduled_for.isoformat() == item["scheduled_for"]
            assert r.starts_on == r.scheduled_for - timedelta(days=1)
            assert r.target_minutes == 135 and r.schedule_snapshot["weekdays"] == [1]
            assert r.context_revision == 2


def test_replace_future_only(coach):
    client, db, member, data = prepared(coach)
    original = send(client, member, commit_data(data, preview(client, member, data))).json()
    with db.begin() as writer:
        writer.execute(
            text("""
        INSERT INTO studio.scheduled_workouts
            (user_id,training_plan_id,training_week_id,program_version_id,program_workout_id,
             origin_kind,scheduled_for,status,user_program_id,sequence_number,request_id)
        SELECT user_id,training_plan_id,training_week_id,program_version_id,program_workout_id,
               r.kind,scheduled_for+r.n,r.state,user_program_id,
               CASE WHEN r.kind='primary' THEN r.n+2 END,
               CASE WHEN r.kind='additional' THEN gen_random_uuid() END
        FROM studio.scheduled_workouts CROSS JOIN
         (VALUES (1,'in_progress','primary'),(2,'completed','primary'),(3,'planned','additional')) AS r(n,state,kind)
        WHERE user_id=:u AND sequence_number=2
        """),
            {"u": member},
        )
    new_day = date.fromisoformat(data["starts_on"]) + timedelta(days=7)
    change = {**data, "starts_on": new_day.isoformat()}
    check = preview(client, member, change)
    assert len(check["cancel"]) == 1
    assert check["cancel"][0]["scheduled_for"] == change["starts_on"]
    assert send(client, member, commit_data(change, check)).status_code == 201
    with db.connect() as conn:
        old = (
            conn.execute(
                text(
                    "SELECT status FROM studio.scheduled_workouts WHERE user_program_id=:a ORDER BY scheduled_for"
                ),
                {"a": original["id"]},
            )
            .scalars()
            .all()
        )
        assert old == ["planned", "cancelled", "in_progress", "completed", "planned"]
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.training_weeks WHERE user_id=:u"), {"u": member}
            )
            == 3
        )


def test_stale_and_replay(coach):
    client, db, member, data = prepared(coach)
    payload = commit_data(data, preview(client, member, data))
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.onboarding_profiles SET row_version=row_version+1,session_minutes=60 WHERE user_id=:u"
            ),
            {"u": member},
        )
    assert send(client, member, payload).status_code == 409
    assert counts(db, member) == [0, 0, 0, 0]
    payload = commit_data(data, preview(client, member, data))
    key = uuid4().hex
    start = Barrier(2)

    def confirm(_):
        start.wait(timeout=10)
        return send(client, member, payload, key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(confirm, range(2))
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert send(client, member, payload).status_code == 409
    assert send(client, member, {**payload, "weekdays": [3]}, key).status_code == 409
    assert counts(db, member) == [1, 1, 2, 2]
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.coach_member_access SET status='revoked',revoked_at=now() WHERE user_id=:u"
            ),
            {"u": member},
        )
    assert send(client, member, payload, key).status_code == 404


@pytest.mark.parametrize(("plan", "profile", "status"), [("pro", False, 422), ("plus", True, 403)])
def test_closed_access(coach, plan, profile, status):
    client, db, member, data = prepared(coach, profile=profile, plan=plan)
    assert send(client, member, data).status_code == status
    assert counts(db, member) == [0, 0, 0, 0]


def test_access_and_private_source(coach):
    client, db, member, data = prepared(coach)
    assert send(client, primary.links.USER, data).status_code == 404
    private = primary.source.source(client)
    assert (
        send(client, member, {**data, "program_version_id": private["version_id"]}).status_code
        == 404
    )
    payload = commit_data(data, preview(client, member, data))
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"),
            {"u": member},
        )
    assert send(client, member, payload).status_code == 403
    assert counts(db, member) == [0, 0, 0, 0]


def test_legacy_replacement_cannot_orphan_and_rollback(coach):
    client, db, member, data = prepared(coach)
    response = send(client, member, commit_data(data, preview(client, member, data)))
    assert response.status_code == 201
    with db.connect() as conn:
        plan_id, revision = conn.execute(
            text("SELECT id,row_version FROM studio.training_plans WHERE user_id=:u"),
            {"u": member},
        ).one()
        assert not conn.scalar(
            text(
                "SELECT has_function_privilege('studio_web', "
                "'studio.assign_primary_anchor(uuid,uuid,date,uuid,integer,uuid)', 'EXECUTE')"
            )
        )
    legacy = {key: data[key] for key in ("program_version_id", "starts_on")}
    legacy.update(
        expected_revision=revision,
        training_plan_id=str(plan_id),
        replaces_assignment_id=response.json()["id"],
    )
    assert send(client, member, legacy).status_code == 409
    assert counts(db, member) == [1, 1, 2, 2]
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT row_version FROM studio.training_plans WHERE user_id=:u"),
                {"u": member},
            )
            == revision
        )
    proposed = preview(client, member, data)
    assert len(proposed["cancel"]) == 2
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_weeks SET status='closed' WHERE user_id=:u"), {"u": member}
        )
    assert send(client, member, commit_data(data, proposed)).status_code == 409
    assert counts(db, member) == [1, 1, 2, 2]


def test_preview_expiry_and_concurrent_different_keys(coach):
    client, db, member, data = prepared(coach)
    payload = commit_data(data, preview(client, member, data))
    expired = "1000000000" + payload["preview_token"][10:]
    assert send(client, member, {**payload, "preview_token": expired}).status_code == 409
    assert counts(db, member) == [0, 0, 0, 0]
    start = Barrier(2)

    def confirm(_):
        start.wait(timeout=10)
        return send(client, member, payload).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirm, range(2))) == [201, 409]
    assert counts(db, member) == [1, 1, 2, 2]


def test_insufficient_days_no_stack(coach):
    client, db, member, data = prepared(coach)
    pub = primary.source.pub
    workouts = primary.source.workouts
    tree = workouts.identity.create(client, visibility="catalog")
    exercise = pub.t.p.published(client)
    for rev in (1, 5):
        workout = workouts.add(client, tree, rev, week_number=1)
        block = pub.t.p.blocks.add(client, workout, rev + 1)
        item = pub.t.p.add(client, block, exercise, rev + 2)
        assert pub.t.put(client, item, [{**pub.t.REPS, "reps_max": 4}], rev + 3).status_code == 200
    assert pub.publish(client, tree, 9, uuid4().hex).status_code == 201
    data["program_version_id"] = tree["version_id"]
    assert send(client, member, {**data, "weekdays": [1]}).status_code == 422
    proposal = preview(client, member, {**data, "weekdays": [3, 7]})
    start = date.fromisoformat(data["starts_on"])
    assert [r["scheduled_for"] for r in proposal["create"]] == [
        start.isoformat(),
        (start + timedelta(days=3)).isoformat(),
    ]
    assert counts(db, member) == [0, 0, 0, 0]


def test_published_title_stays_pinned(coach):
    client, _, member, data = prepared(coach)
    initial = preview(client, member, data)
    draft = primary.source.clone(client, {"version_id": data["program_version_id"]}).json()
    assert (
        client.patch(
            f"/api/programs/{draft['id']}",
            json={"expected_revision": draft["revision"], "title": "Unpublished edit"},
        ).status_code
        == 200
    )
    assert preview(client, member, data)["title"] == initial["title"]


def test_move_start_earlier_replaces_entire_future_chain(coach):
    client, db, member, data = prepared(coach)
    later = date.fromisoformat(data["starts_on"]) + timedelta(days=7)
    for proposal in (data, {**data, "starts_on": later.isoformat()}):
        assert (
            send(
                client, member, commit_data(proposal, preview(client, member, proposal))
            ).status_code
            == 201
        )
    earlier = {**data, "weekdays": [1]}
    change = preview(client, member, earlier)
    assert len(change["cancel"]) == 3
    assert send(client, member, commit_data(earlier, change)).status_code == 201
    with db.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM studio.scheduled_workouts WHERE user_id=:u AND status='planned'"
                ),
                {"u": member},
            )
            == 2
        )


def test_adjacent_weeks_cannot_overlap_after_timezone_change(coach):
    client, db, member, data = prepared(coach)

    def timezone(zone):
        with db.begin() as writer:
            writer.execute(
                text("UPDATE studio.users SET timezone=:zone WHERE id=:u"),
                {"u": member, "zone": zone},
            )

    timezone("Europe/Dublin")
    assert send(client, member, commit_data(data, preview(client, member, data))).status_code == 201
    timezone("Europe/Kyiv")
    next_week = date.fromisoformat(data["starts_on"]) + timedelta(days=14)
    assert send(client, member, {**data, "starts_on": next_week.isoformat()}).status_code == 409
    assert counts(db, member) == [1, 1, 2, 2]
