"""Roster access is conjunctive: a trusted role and an explicit current grant."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.accounts import roles

from server.tests.integration.database.test_auth_storage import (  # noqa: F401
    USER,
    database_engine,
    storage_db,
)
from server.tests.security.accounts import test_profile_preferences as support
from server.tests.support.actors import role_session

flow = support.flow
device = support.device
URL = "/api/coach/clients"
GRANT = text(
    "INSERT INTO studio.coach_member_access (coach_user_id,user_id,source) "
    "VALUES (:coach,:member,'operator')"
)


@pytest.fixture
def coach(device):
    open_device, db, auth_id = device
    client = open_device()
    actor = UUID(client.get("/api/me/profile").json()["id"])
    with db.begin() as conn:
        roles.grant_coach(conn, auth_id, actor="operator")
    return client, db, actor, auth_id


def grant(db, actor):
    with db.begin() as conn:
        assert conn.scalar(text("SELECT to_regclass('studio.coach_member_access')")), (
            "missing grant table"
        )
        conn.execute(GRANT, {"coach": actor, "member": USER})


def test_authorized_roster_only(coach):
    client, db, actor, _ = coach
    response = client.get(URL)
    assert response.status_code == 200 and response.json() == {"clients": [], "next": None}
    assert client.get(f"{URL}/{USER}").status_code == 404
    grant(db, actor)
    result = client.get(URL)
    assert result.headers["cache-control"] == "no-store"
    expected = {"id": str(USER), "first_name": None, "last_name": None}
    assert result.json() == {"clients": [expected], "next": None}
    assert client.get(f"{URL}/{USER}").json() == expected
    assert client.get(f"{URL}/{actor}").status_code == 404
    assert client.get(URL, params={"after": str(USER)}).json()["clients"] == []
    assert client.get(URL, params={"limit": 101}).status_code == 422
    assert client.get("/api/me/profile").json()["id"] == str(actor)
    with role_session(db, "studio_web", actor) as session:
        assert session.scalars(text("SELECT id FROM studio.users")).all() == [actor]
    with role_session(db, "studio_web", USER) as session:
        assert session.execute(text("SELECT * FROM studio.coach_roster")).all() == []


def test_revoked_access_hides_private(coach):
    client, db, actor, auth_id = coach
    grant(db, actor)
    target = f"{URL}/{USER}"
    assert client.get(target).status_code == 200
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.coach_member_access SET status='revoked', revoked_at=now() "
                "WHERE coach_user_id=:id"
            ),
            {"id": actor},
        )
    for path in [target, f"{URL}/{uuid4()}"]:
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
        assert str(USER) not in response.text
    assert client.get(URL).json()["clients"] == []
    grant(db, actor)
    assert client.get(target).status_code == 200
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    assert client.get(target).status_code == 403
    with role_session(db, "studio_web", actor) as session:
        assert session.execute(text("SELECT * FROM studio.coach_roster")).all() == []


def test_inactive_or_future_grant_hidden(coach):
    client, db, actor, _ = coach
    grant(db, actor)
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.coach_member_access SET granted_at=now()+interval '1 day' "
                "WHERE coach_user_id=:id"
            ),
            {"id": actor},
        )
    assert client.get(f"{URL}/{USER}").status_code == 404
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.coach_member_access SET granted_at=now() WHERE coach_user_id=:id"),
            {"id": actor},
        )
    with role_session(db, "studio_web", actor) as session:
        assert session.scalars(text("SELECT id FROM studio.coach_roster")).all() == [USER]
    with db.connect() as conn, conn.begin():
        conn.execute(text("UPDATE studio.users SET is_active=false WHERE id=:id"), {"id": USER})
        conn.execute(text("SET LOCAL ROLE studio_web"))
        conn.execute(text("SELECT set_config('studio.user_id',:id,true)"), {"id": str(actor)})
        assert conn.execute(text("SELECT id FROM studio.coach_roster")).all() == []
        conn.rollback()


def test_no_fake_team(coach):
    _, db, actor, _ = coach
    grant(db, actor)
    with db.begin() as conn:
        for member in [USER, actor]:
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(GRANT, {"coach": actor, "member": member})
        assert conn.scalar(
            text(
                "SELECT relrowsecurity FROM pg_class WHERE oid='studio.coach_member_access'::regclass"
            )
        )
        for role in ["anon", "authenticated", "studio_web", "studio_worker", "studio_auth_runtime"]:
            assert not conn.scalar(
                text(
                    "SELECT has_table_privilege(:role,'studio.coach_member_access','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')"
                ),
                {"role": role},
            )
            assert conn.scalar(
                text("SELECT has_table_privilege(:role,'studio.coach_roster','SELECT')"),
                {"role": role},
            ) == (role == "studio_web")


def test_client_cannot_grant(device):
    open_device, db, _ = device
    client = open_device()
    member = UUID(client.get("/api/me/profile").json()["id"])
    assert client.get(URL + "?role=coach").status_code == 403
    assert client.get(f"{URL}/{USER}").status_code == 403
    assert client.post(URL, json={"member": str(USER)}).status_code == 405
    with (
        pytest.raises(ProgrammingError) as error,
        role_session(db, "studio_web", member) as session,
    ):
        session.execute(GRANT, {"coach": member, "member": USER})
    assert error.value.orig.sqlstate == "42501"
    client.cookies.clear()
    assert client.get(URL).status_code == 401


def test_cancel_before_access_starts(coach):
    client, db, actor, _ = coach
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO studio.coach_member_access "
                "(coach_user_id,user_id,source,granted_at) "
                "VALUES (:coach,:member,'operator',now()+interval '1 day')"
            ),
            {"coach": actor, "member": USER},
        )
    with db.begin() as conn:
        assert (
            conn.execute(
                text(
                    "UPDATE studio.coach_member_access SET status='revoked', revoked_at=now() "
                    "WHERE coach_user_id=:id AND status='active'"
                ),
                {"id": actor},
            ).rowcount
            == 1
        )
    assert client.get(f"{URL}/{USER}").status_code == 404
    grant(db, actor)
    assert client.get(f"{URL}/{USER}").status_code == 200
