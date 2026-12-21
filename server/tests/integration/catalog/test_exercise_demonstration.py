"""Only a pre-approved studio example can accompany a published version."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.accounts import roles

from server.tests.integration.catalog import test_browse_access as support
from server.tests.support.actors import role_session

database_engine = support.database_engine
storage_db = support.storage_db
flow = support.flow
device = support.device
coach = support.coach
create = support.support.setup.create
publish = support.support.publish
BASE = support.support.URL
DATA = support.support.setup.DRAFT
EXAMPLE = "https://youtu.be/ABCDEFGHIJK"
REPLACEMENT = "https://youtu.be/KJIHGFEDCBA"


def approve(db, draft, link=EXAMPLE, revision=1):
    with db.begin() as conn:
        return conn.scalar(
            text("""
INSERT INTO studio_private.exercise_demo_approvals
(exercise_id,source_revision,url,source) VALUES (:id,:revision,:url,'studio') RETURNING id
"""),
            {"id": draft["id"], "revision": revision, "url": link},
        )


def read(client, draft, version=1):
    response = client.get(f"{support.ROOT}/{draft['id']}/versions/{version}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_unavailable_example(coach):
    client, db, actor, _ = coach
    draft = create(client, {**DATA, "demo_url": EXAMPLE})
    assert publish(client, draft, uuid4().hex).status_code == 201
    result = read(client, draft)
    assert result["demonstration"] == {"status": "unavailable"}
    assert EXAMPLE not in str(result)
    # A late approval can never retrofit the published version.
    approve(db, draft)
    assert read(client, draft) == result
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
        session.execute(text("SELECT * FROM studio_private.exercise_demo_approvals"))
    with pytest.raises(IntegrityError), db.begin() as conn:
        conn.execute(
            text("""INSERT INTO studio_private.exercise_demo_approvals
(exercise_id,source_revision,url,source) VALUES (:id,2,:url,'client')"""),
            {"id": draft["id"], "url": EXAMPLE},
        )


def test_published_example(coach):
    client, db, actor, auth = coach
    draft = create(client, {**DATA, "demo_url": EXAMPLE})
    granted = approve(db, draft)
    assert publish(client, draft, uuid4().hex).status_code == 201
    with db.begin() as conn:
        roles.revoke_coach(conn, auth, actor="operator")
    support.subscribe(db, actor, "essential")
    result = read(client, draft)
    assert result["demonstration"] == {"status": "approved", "url": EXAMPLE}
    assert result["instructions"] == DATA["translations"][0]["instructions"]
    assert str(granted) not in str(result)
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio_private.exercise_demo_approvals SET revoked_at=now() WHERE id=:id"),
            {"id": granted},
        )
    after = read(client, draft)
    assert after["demonstration"] == {"status": "unavailable"}
    assert EXAMPLE not in str(after)
    assert after["instructions"] == result["instructions"]


def test_old_example_immutable(coach):
    client, db, _, _ = coach
    draft = create(client, {**DATA, "demo_url": EXAMPLE})
    granted = approve(db, draft)
    assert publish(client, draft, uuid4().hex).status_code == 201
    old = read(client, draft)
    assert old["demonstration"]["url"] == EXAMPLE
    assert (
        client.patch(
            f"{BASE}/{draft['id']}", json={"expected_revision": 1, "demo_url": REPLACEMENT}
        ).status_code
        == 200
    )
    approve(db, draft, REPLACEMENT, 2)
    assert publish(client, draft, uuid4().hex, 2).status_code == 201
    assert read(client, draft, 2)["demonstration"]["url"] == REPLACEMENT
    assert read(client, draft) == old
    with pytest.raises(IntegrityError), db.begin() as conn:
        conn.execute(
            text("UPDATE studio_private.exercise_demo_approvals SET url=:url WHERE id=:id"),
            {"url": REPLACEMENT, "id": granted},
        )


def test_approval_scope(coach):
    client, db, _, _ = coach
    draft = create(client, {**DATA, "demo_url": EXAMPLE})
    other = create(client, {**DATA, "demo_url": EXAMPLE})
    with pytest.raises(IntegrityError):
        approve(db, draft, REPLACEMENT)
    with pytest.raises(IntegrityError):
        approve(db, other, EXAMPLE, 2)
    for record in [draft, other]:
        assert publish(client, record, uuid4().hex).status_code == 201
        assert read(client, record)["demonstration"] == {"status": "unavailable"}


def test_future_approval_does_not_expose_link(coach):
    client, db, _, _ = coach
    draft = create(client, {**DATA, "demo_url": EXAMPLE})
    with db.begin() as conn:
        conn.execute(
            text("""
INSERT INTO studio_private.exercise_demo_approvals
(exercise_id,source_revision,url,source,approved_at)
VALUES (:id,1,:url,'studio',now()+interval '1 day')
"""),
            {"id": draft["id"], "url": EXAMPLE},
        )
    assert publish(client, draft, uuid4().hex).status_code == 201
    assert read(client, draft)["demonstration"] == {"status": "unavailable"}
    with db.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT demo_approval_id IS NULL FROM studio.exercise_versions WHERE exercise_id=:id"
                ),
                {"id": draft["id"]},
            )
            is True
        )
