"""Local Sundays, immutable budgets and ownership tested on isolated PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.shared.authorization import SubscriptionRequired
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.planning import test_single_plan as plans
from server.tests.support.actors import role_session

database_engine = plans.database_engine
storage_db = plans.storage_db
flow = plans.flow
device = plans.device
coach = plans.coach
SUNDAY = datetime(2026, 3, 29, tzinfo=UTC)


def prepare(coach, *, profile=True, plan="essential"):
    _, db, owner = plans.identity.member(coach, plan)
    with db.begin() as writer:
        assert writer.scalar(text("SELECT to_regclass('studio.training_weeks')")), (
            "missing weekly snapshots"
        )
        writer.execute(
            text("UPDATE studio.users SET timezone='Europe/Dublin' WHERE id=:u"), {"u": owner}
        )
        if profile:
            writer.execute(
                text("""
                INSERT INTO studio.onboarding_profiles
                (user_id,goal_codes,self_reported_level,session_minutes,weekdays)
                VALUES (:u,'{handstand}',2,45,'{1,3,7}')
            """),
                {"u": owner},
            )
    return db, owner


def week(db, owner, at=SUNDAY, barrier=None):
    from studio.planning.weeks import ensure_week

    with role_session(db, "studio_web", owner) as session:
        if barrier:
            barrier.wait(timeout=10)
        return ensure_week(session, Actor(owner), at, ready=plans.READY)


def test_sunday_boundary(coach):
    db, owner = prepare(coach)
    before = week(db, owner, SUNDAY - timedelta(microseconds=1))
    after = week(db, owner)
    assert before.id != after.id and before.ends_at == after.starts_at == SUNDAY
    assert before.ends_on == after.starts_on == date(2026, 3, 29)
    assert after.ends_on == date(2026, 4, 5)
    assert after.user_id == owner and after.timezone_snapshot == "Europe/Dublin"


@pytest.mark.parametrize(
    ("day", "hours"), [(SUNDAY, 167), (datetime(2026, 10, 25, tzinfo=UTC), 169)]
)
def test_dst_variable_week_length(coach, day, hours):
    db, owner = prepare(coach)
    period = week(db, owner, day)
    assert period.ends_at - period.starts_at == timedelta(hours=hours)
    assert period.starts_on == day.date() and period.ends_on == day.date() + timedelta(days=7)
    assert week(db, owner, period.ends_at).starts_at == period.ends_at


def test_target_snapshot(coach):
    db, owner = prepare(coach)
    first = week(db, owner)
    assert first.target_minutes == 135
    assert first.plan_snapshot == {"weekdays": [1, 3, 7], "session_minutes": 45}
    with db.begin() as writer:
        writer.execute(
            text(
                "UPDATE studio.onboarding_profiles SET weekdays='{2,4}',session_minutes=30 WHERE user_id=:u"
            ),
            {"u": owner},
        )
    assert week(db, owner, SUNDAY + timedelta(days=4)) == first
    assert week(db, owner, first.ends_at).target_minutes == 60


def test_no_overlapping_weeks(coach):
    db, owner = prepare(coach)
    from studio.planning.weeks import WeekConflict

    first = week(db, owner)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.users SET timezone='Europe/Kyiv' WHERE id=:u"), {"u": owner}
        )
        with pytest.raises(IntegrityError) as failure, writer.begin_nested():
            writer.execute(
                text("""
                INSERT INTO studio.training_weeks
                (user_id,training_plan_id,starts_on,ends_on,starts_at,ends_at,timezone_snapshot,target_minutes,plan_snapshot)
                SELECT user_id,training_plan_id,ends_on,ends_on+7,
                  ends_on::timestamp AT TIME ZONE 'Europe/Kyiv',
                  (ends_on+7)::timestamp AT TIME ZONE 'Europe/Kyiv','Europe/Kyiv',target_minutes,plan_snapshot
                FROM studio.training_weeks WHERE id=:id
            """),
                {"id": first.id},
            )
        assert failure.value.orig.sqlstate == "23P01"
    assert week(db, owner, first.ends_at - timedelta(seconds=1)) == first
    with pytest.raises(WeekConflict):
        week(db, owner, first.ends_at)
    assert week(db, owner, first.ends_at + timedelta(days=7)).timezone_snapshot == "Europe/Kyiv"


def test_concurrent_same_week(coach):
    db, owner = prepare(coach)
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: week(db, owner, barrier=barrier), range(2)))
    assert a == b
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.training_weeks WHERE user_id=:u"), {"u": owner}
            )
            == 1
        )


def test_week_privacy_and_owner_chain(coach):
    db, owner = prepare(coach)
    first = week(db, owner)
    with role_session(db, "studio_web", USER) as session:
        assert (
            session.scalar(
                text("SELECT id FROM studio.training_weeks WHERE id=:id"), {"id": first.id}
            )
            is None
        )
        assert (
            session.scalar(
                text("SELECT studio.ensure_training_week(:plan,:at)"),
                {"plan": first.training_plan_id, "at": SUNDAY},
            )
            is None
        )
    with role_session(db, "studio_web", owner) as session:
        for stmt in (
            "UPDATE studio.training_weeks SET target_minutes=0",
            "DELETE FROM studio.training_weeks",
        ):
            with pytest.raises(ProgrammingError), session.begin_nested():
                session.execute(text(stmt))
    with db.begin() as writer:
        with pytest.raises(IntegrityError) as failure, writer.begin_nested():
            writer.execute(
                text("""
                INSERT INTO studio.training_weeks
                (user_id,training_plan_id,starts_on,ends_on,starts_at,ends_at,timezone_snapshot,target_minutes,plan_snapshot)
                SELECT :other,training_plan_id,starts_on,ends_on,starts_at,ends_at,timezone_snapshot,target_minutes,plan_snapshot
                FROM studio.training_weeks WHERE id=:id
            """),
                {"other": USER, "id": first.id},
            )
        assert failure.value.orig.diag.constraint_name == "fk_week_owner"


def test_missing_profile_leaves_no_fake_goal(coach):
    db, owner = prepare(coach, profile=False)
    from studio.planning.weeks import ScheduleRequired

    with pytest.raises(ScheduleRequired):
        week(db, owner)
    with db.connect() as conn:
        for table in ("training_plans", "training_weeks"):
            assert not conn.scalar(
                text(f"SELECT count(*) FROM studio.{table} WHERE user_id=:u"), {"u": owner}
            )


def test_denied_and_naive_time(coach):
    db, owner = prepare(coach, plan=None)
    with pytest.raises(ValueError):
        week(db, owner, SUNDAY.replace(tzinfo=None))
    with pytest.raises(SubscriptionRequired):
        week(db, owner)


def test_repeated_midnight_belongs_to_new_sunday(coach):
    db, owner = prepare(coach)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.users SET timezone='America/Havana' WHERE id=:u"), {"u": owner}
        )
    first = datetime(2026, 11, 1, 4, 30, tzinfo=UTC)
    second = first + timedelta(hours=1)
    period = week(db, owner, first)
    assert period.starts_at == first - timedelta(minutes=30)
    assert week(db, owner, first) == week(db, owner, second) == period
    assert week(db, owner, period.starts_at - timedelta(microseconds=1)).ends_at == period.starts_at
