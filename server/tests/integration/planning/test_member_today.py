"""Client dashboard and calendar read only the authenticated member's own plan."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from studio.shared.context import Actor

from server.tests.integration.planning import test_coach_calendar as calendar
from server.tests.integration.planning import test_scheduled_occurrences as slots
from server.tests.support.actors import role_session

database_engine = slots.database_engine
storage_db = slots.storage_db
flow = slots.flow
device = slots.device
coach = slots.coach

PLAN = "/api/me/plan"
CALENDAR = "/api/me/calendar"


def own(coach):
    source = slots.published(coach[0])
    client, db, user = slots.assignments.source.workouts.identity.member(coach)
    with db.begin() as writer:
        writer.execute(
            text("""
            INSERT INTO studio.onboarding_profiles
            (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
            VALUES (:u,'{handstand}',2,30,'{1,3}')
        """),
            {"u": user},
        )
    return client, db, user, source


def add(db, user, source, delta):
    noon = (datetime.now(UTC) + timedelta(days=delta)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    week = slots.weeks.week(db, user, noon)
    return slots.schedule(
        db,
        user,
        {
            **source,
            "training_week_id": week.id,
            "origin_kind": "additional",
            "scheduled_for": noon.date(),
            "request_id": uuid4(),
        },
    )


def test_empty_plan_waiting_and_access(coach):
    client, db, user, _ = own(coach)
    result = client.get(PLAN)
    assert result.status_code == 200, "member plan read missing"
    assert result.headers["cache-control"] == "no-store"
    assert all(result.json()[key] is None for key in ("plan", "primary", "next"))
    assert calendar.counts(db, user) == [0, 0, 0, 0]
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='past_due' WHERE user_id=:u"), {"u": user}
        )
    assert client.get(PLAN).status_code == 402
    assert (
        client.get(CALENDAR, params={"from": "2027-01-01", "to": "2027-01-12"}).status_code == 402
    )
    client.cookies.clear()
    assert client.get(PLAN).status_code == 401


def test_next_actual_occurrence_and_bounded_calendar(coach):
    client, db, user, source = own(coach)
    late = add(db, user, source, 8)
    earlier = add(db, user, source, 2)
    past = add(db, user, source, -3)
    cancelled = add(db, user, source, 1)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.scheduled_workouts SET status='cancelled' WHERE id=:id"),
            {"id": cancelled.id},
        )
    record = client.get(PLAN).json()
    assert record["primary"] is None
    item = record["next"]
    assert item["id"] == str(earlier.id) and item["status"] == "planned"
    assert (
        item["scheduled_for"] == earlier.scheduled_for.isoformat() and item["scheduled_at"] is None
    )
    assert item["program_version_id"] == str(source["program_version_id"])
    assert item["program_workout_id"] == str(source["program_workout_id"])
    assert item["titles"]["uk"] and item["titles"]["en"] and item["planned_minutes"] > 0
    assert item["program_title"] and item["origin_kind"] == "additional"
    assert "user_id" not in item and "coach_user_id" not in record["plan"]
    params = {"from": past.scheduled_for.isoformat(), "to": late.scheduled_for.isoformat()}
    result = client.get(CALENDAR, params=params)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    assert [r["id"] for r in result.json()["items"]] == [str(r.id) for r in (past, earlier, late)]
    assert client.get(CALENDAR, params={**params, "to": params["from"]}).json()["items"][0][
        "id"
    ] == str(past.id)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.scheduled_workouts SET status='in_progress' WHERE id=:id"),
            {"id": late.id},
        )
    assert client.get(PLAN).json()["next"]["id"] == str(late.id)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.training_plans SET status='paused' WHERE user_id=:u"), {"u": user}
        )
    assert client.get(PLAN).json()["next"] is None


def test_primary_kept_separate_and_no_other_member(coach):
    client, db, member, data = calendar.prepared(coach)
    proposal = calendar.preview(client, member, data)
    result = calendar.send(client, member, calendar.commit_data(data, proposal))
    assert result.status_code == 201
    from studio.planning.queries import overview

    def transaction(actor):
        return role_session(db, "studio_web", actor.user_id)

    response = overview(transaction, Actor(member))
    assert str(response["primary"]["id"]) == result.json()["id"]
    assert response["primary"]["version_number"] == 1
    assert response["next"]["program_title"] == proposal["title"]
    assert (
        str(response["next"]["program_workout_id"]) == proposal["create"][0]["program_workout_id"]
    )
    slots.assignments.source.workouts.identity.member(coach)
    assert client.get(PLAN, params={"user_id": str(member)}).json()["next"] is None
    params = {
        "user_id": str(member),
        "from": data["starts_on"],
        "to": proposal["create"][-1]["scheduled_for"],
    }
    assert client.get(CALENDAR, params=params).json()["items"] == []


def test_archive_hides_unavailable_titles(coach):
    client, db, user, source = own(coach)
    add(db, user, source, 2)
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.programs SET archived_at=now() WHERE id IN (SELECT program_id "
                "FROM studio.program_versions WHERE id=:id)"
            ),
            {"id": source["program_version_id"]},
        )
    item = client.get(PLAN).json()["next"]
    assert item["titles"] is None and item["program_title"] is None
    assert item["program_workout_id"] is None and item["program_version_id"] is None
    assert item["scheduled_for"] and item["status"] == "planned"


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2027-01-31", "2027-01-30"),
        ("2027-01-01", "2027-02-12"),
        ("2027-01-01T00:00:00", "2027-01-02"),
        ("0", "2027-01-03"),
    ],
)
def test_bad_intervals(device, start, end):
    assert device[0]().get(CALENDAR, params={"from": start, "to": end}).status_code == 422


def test_timed_session_survives_profile_zone_change(coach):
    from zoneinfo import ZoneInfo

    client, db, user, source = own(coach)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.users SET timezone='Pacific/Pago_Pago' WHERE id=:u"), {"u": user}
        )
    at = (datetime.now(UTC) + timedelta(minutes=20)).replace(microsecond=0)
    day = at.astimezone(ZoneInfo("Pacific/Pago_Pago")).date()
    period = slots.weeks.week(db, user, at)
    scheduled = slots.schedule(
        db,
        user,
        {
            **source,
            "training_week_id": period.id,
            "origin_kind": "additional",
            "scheduled_for": day,
            "scheduled_at": at,
            "request_id": uuid4(),
        },
    )
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.users SET timezone='Pacific/Kiritimati' WHERE id=:u"), {"u": user}
        )
    record = client.get(PLAN).json()
    assert record["next"] is not None
    assert record["next"]["id"] == str(scheduled.id)
    assert record["next"]["timezone"] == "Pacific/Pago_Pago"
    assert record["next"]["scheduled_for"] == day.isoformat()
    assert record["timezone"] == "Pacific/Kiritimati"
