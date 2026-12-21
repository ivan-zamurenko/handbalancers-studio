"""Publish immutable versions of synthetic drafts only in a disposable database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.accounts import roles

from server.tests.integration.catalog import test_exercise_drafts as setup
from server.tests.support.actors import role_session

database_engine = setup.database_engine
storage_db = setup.storage_db
flow = setup.flow
device = setup.device
coach = setup.coach
URL = setup.URL


def publish(client, draft, key, revision=1):
    return client.post(
        f"{URL}/{draft['id']}/publish",
        headers={"Idempotency-Key": key},
        json={"expected_revision": revision},
    )


def versions(db, draft):
    with db.connect() as conn:
        return (
            conn.execute(
                text("""
SELECT * FROM studio.exercise_versions WHERE exercise_id=:id ORDER BY version_number
"""),
                {"id": draft["id"]},
            )
            .mappings()
            .all()
        )


def test_publish_complete_draft(coach):
    client, db, actor, _ = coach
    draft = setup.create(client)
    key = uuid4().hex
    response = publish(client, draft, key)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    replay = publish(client, draft, key)
    assert replay.status_code == 201 and response.json() == replay.json()
    (row,) = versions(db, draft)
    assert response.json() == {
        "id": str(row["id"]),
        "version_number": 1,
        "exercise_id": draft["id"],
    }
    assert row["published_by_user_id"] == actor
    assert row["translations_snapshot"] == draft["translations"]
    assert row["tracking_kind"] == draft["tracking_kind"]
    assert row["metadata_schema_version"] == 1
    assert row["planning_metadata"] == {"completeness": "unknown"}
    assert row["demo_url"] is None
    other = setup.create(client)
    for conflict in (publish(client, draft, key, 2), publish(client, other, key)):
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "idempotency_mismatch"
    assert not versions(db, other)


def test_immutable_snapshot(coach):
    client, db, actor, _ = coach
    draft = setup.create(client)
    assert publish(client, draft, uuid4().hex).status_code == 201
    for sql in (
        "UPDATE studio.exercise_versions SET tracking_kind='duration' WHERE exercise_id=:id",
        "DELETE FROM studio.exercise_versions WHERE exercise_id=:id",
    ):
        with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
            session.execute(text(sql), {"id": draft["id"]})
        with pytest.raises(IntegrityError), db.begin() as conn:
            conn.execute(text(sql), {"id": draft["id"]})
    (row,) = versions(db, draft)
    assert row["tracking_kind"] == "reps"


@pytest.mark.parametrize("same_key", [True, False])
def test_parallel_publish(coach, same_key):
    client, db, _, _ = coach
    draft = setup.create(client)
    key = uuid4().hex
    barrier = Barrier(2)

    def submit(token):
        barrier.wait(timeout=10)
        return publish(client, draft, token)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, [key, key if same_key else uuid4().hex]))
    if same_key:
        assert all(r.status_code == 201 for r in results)
        assert results[0].json() == results[1].json()
    else:
        assert sorted(r.status_code for r in results) == [201, 409]
    assert [v["version_number"] for v in versions(db, draft)] == [1]


def test_edit_draft_keeps_old(coach):
    client, db, _, _ = coach
    draft = setup.create(client)
    key = uuid4().hex
    original = publish(client, draft, key)
    assert original.status_code == 201
    revised = [{**t, "instructions": t["instructions"] + "!"} for t in draft["translations"]]
    result = client.patch(
        f"{URL}/{draft['id']}",
        json={"expected_revision": 1, "translations": revised, "tracking_kind": "duration"},
    )
    assert result.status_code == 200
    assert publish(client, draft, uuid4().hex).status_code == 409
    current = publish(client, draft, uuid4().hex, 2)
    assert current.status_code == 201 and current.json()["version_number"] == 2
    assert publish(client, draft, key).json() == original.json()
    old, new = versions(db, draft)
    assert old["translations_snapshot"] == draft["translations"]
    assert new["translations_snapshot"] == revised
    assert (old["tracking_kind"], new["tracking_kind"]) == ("reps", "duration")


def test_access_required_on_publish_and_replay(coach):
    client, db, _, auth_id = coach
    draft = setup.create(client)
    path = f"{URL}/{draft['id']}/publish"
    key = uuid4().hex
    assert client.post(path, json={"expected_revision": 1}).status_code == 422
    assert (
        client.post(
            path,
            headers={"Idempotency-Key": key, "X-CSRF-Token": "wrong"},
            json={"expected_revision": 1},
        ).status_code
        == 403
    )
    assert publish(client, draft, key).status_code == 201
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    for token in (key, uuid4().hex):
        assert publish(client, draft, token).status_code == 403
    assert len(versions(db, draft)) == 1


def test_incomplete_draft_rolls_back_without_receipt(coach):
    client, db, _, _ = coach
    draft = setup.create(client)
    key = uuid4().hex
    with db.begin() as conn:
        conn.execute(
            text("DELETE FROM studio.exercise_translations WHERE exercise_id=:id AND locale='en'"),
            {"id": draft["id"]},
        )
    assert publish(client, draft, key).status_code == 422
    assert not versions(db, draft)
    with db.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM studio_private.idempotency_records WHERE idempotency_key=:key"
                ),
                {"key": key},
            )
            == 0
        )


def test_ambiguous_request_key_cannot_create_a_version(coach):
    client, db, _, _ = coach
    draft = setup.create(client)
    path = f"{URL}/{draft['id']}/publish"
    response = client.post(
        path,
        headers=[("Idempotency-Key", "first"), ("Idempotency-Key", "second")],
        json={"expected_revision": 1},
    )
    assert response.status_code == 422
    assert not versions(db, draft)


def test_database_rejects_an_invented_snapshot(coach):
    client, db, actor, _ = coach
    draft = setup.create(client)
    with pytest.raises(IntegrityError), role_session(db, "studio_web", actor) as session:
        session.execute(
            text("""
INSERT INTO studio.exercise_versions
(exercise_id,source_revision,version_number,tracking_kind,translations_snapshot,category_codes,
 metadata_schema_version,planning_metadata,published_by_user_id)
VALUES (:id,1,1,'reps','[{"locale":"uk"},{"locale":"en"}]',ARRAY[]::text[],
    1,'{"completeness":"unknown"}',:actor)
"""),
            {"id": draft["id"], "actor": actor},
        )
    assert not versions(db, draft)
    assert publish(client, draft, uuid4().hex).status_code == 201
