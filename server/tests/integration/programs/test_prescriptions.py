"""Prescriptions pin the exact accessible version, not mutable exercise content."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from server.tests.integration.catalog import test_exercise_publish as catalog
from server.tests.integration.programs import test_block_structure as blocks
from server.tests.support.actors import role_session

database_engine = blocks.database_engine
storage_db = blocks.storage_db
flow = blocks.flow
device = blocks.device
coach = blocks.coach


def published(client):
    draft = catalog.setup.create(client)
    result = catalog.publish(client, draft, uuid4().hex)
    assert result.status_code == 201
    return {"exercise_id": draft["id"], "exercise_version_id": result.json()["id"]}


def base(client):
    draft, workout = blocks.base(client)
    return draft, blocks.add(client, workout)


def url(block):
    return f"/api/workout-blocks/{block['id']}/exercises"


def body(source, revision=3):
    return {**source, "side_mode": "none", "expected_revision": revision}


def add(client, block, source, revision=3):
    response = client.post(url(block), json=body(source, revision))
    assert response.status_code == 201
    result = response.json()
    assert result["revision"] == revision + 1 and response.headers["cache-control"] == "no-store"
    return result


def test_published_exercise_only(coach):
    client, db, actor, _ = coach
    draft = catalog.setup.create(client)
    source = published(client)
    blocks.support.identity.member(coach)
    _, block = base(client)
    for invalid in [
        {"exercise_id": draft["id"], "exercise_version_id": draft["id"]},
        {"exercise_id": draft["id"], "exercise_version_id": str(uuid4())},
    ]:
        assert client.post(url(block), json=body(invalid)).status_code == 422
    exercise = add(client, block, source)
    assert exercise["exercise_version_id"] == source["exercise_version_id"]
    assert exercise["position"] == 1 and add(client, block, source, 4)["position"] == 2
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.exercises SET archived_at=now() WHERE id=:e"),
            {"e": source["exercise_id"]},
        )
    assert client.post(url(block), json=body(source, 5)).status_code == 422
    with role_session(db, "studio_web", actor) as session:
        assert (
            session.scalar(
                text("SELECT count(*) FROM studio.program_exercises WHERE workout_block_id=:b"),
                {"b": block["id"]},
            )
            == 2
        )
    with pytest.raises(DBAPIError) as error, role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.program_exercises(workout_block_id,program_version_id,exercise_id,exercise_version_id,position,side_mode) VALUES(:b,:v,:e,:x,3,'none')"
            ),
            {
                "b": block["id"],
                "v": block["program_version_id"],
                "e": source["exercise_id"],
                "x": source["exercise_version_id"],
            },
        )
    assert error.value.orig.sqlstate == "42501"


def test_exercise_version_matches_identity(coach):
    client, db, _, _ = coach
    a, b = published(client), published(client)
    _, block = base(client)
    invalid = {**a, "exercise_version_id": b["exercise_version_id"]}
    assert client.post(url(block), json=body(invalid)).status_code == 422
    exercise = add(client, block, a)
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        conn.execute(
            text("UPDATE studio.program_exercises SET exercise_id=:e WHERE id=:id"),
            {"e": b["exercise_id"], "id": exercise["id"]},
        )
    assert error.value.orig.sqlstate == "23503"


def test_source_revision_frozen(coach):
    client, db, _, _ = coach
    source = published(client)
    _, block = base(client)
    prescribed = add(client, block, source)
    path = f"/api/program-exercises/{prescribed['id']}"
    updated = client.patch(
        catalog.URL + "/" + source["exercise_id"],
        json={"expected_revision": 1, "tracking_kind": "duration"},
    )
    assert updated.status_code == 200
    latest = catalog.publish(client, updated.json(), uuid4().hex, 2).json()
    assert latest["id"] != source["exercise_version_id"]
    notes = {"uk": "З опорою", "en": "Use support"}
    change = client.patch(path, json={"expected_revision": 4, "notes_snapshot": notes})
    assert change.status_code == 200 and change.json() == {
        **prescribed,
        "notes_snapshot": notes,
        "revision": 5,
    }
    assert (
        client.patch(path, json={"expected_revision": 4, "side_mode": "per_side"}).status_code
        == 409
    )
    assert (
        client.patch(
            path, json={"expected_revision": 5, "exercise_version_id": latest["id"]}
        ).status_code
        == 422
    )
    with db.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT v.tracking_kind FROM studio.program_exercises e JOIN studio.exercise_versions v ON v.id=e.exercise_version_id WHERE e.id=:id"
                ),
                {"id": prescribed["id"]},
            )
            == "reps"
        )


def test_block_version_matches(coach):
    client, db, _, _ = coach
    source = published(client)
    draft, block = base(client)
    other, second = base(client)
    assert (
        client.post(
            url(second), json={**body(source), "program_version_id": draft["version_id"]}
        ).status_code
        == 422
    )
    item = add(client, block, source)
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        conn.execute(
            text("UPDATE studio.program_exercises SET workout_block_id=:b WHERE id=:id"),
            {"b": second["id"], "id": item["id"]},
        )
    assert error.value.orig.sqlstate == "23503"
    with role_session(db, "studio_web", catalog.setup.storage.USER) as session:
        assert (
            session.scalar(
                text("SELECT count(*) FROM studio.program_exercises WHERE id=:id"),
                {"id": item["id"]},
            )
            == 0
        )
    assert client.get("/api/programs/" + other["id"]).json()["revision"] == 3


def test_conflicting_changes_and_paid_guard(coach):
    client, db, actor, _ = coach
    source = published(client)
    blocks.support.identity.member(coach)
    _, block = base(client)
    item = add(client, block, source)
    path = "/api/program-exercises/" + item["id"]
    barrier = Barrier(2)

    def change(mode):
        barrier.wait(timeout=5)
        return client.patch(path, json={"expected_revision": 4, "side_mode": mode}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(change, ["per_side", "bilateral"])) == [200, 409]
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert client.patch(path, json={"expected_revision": 5, "side_mode": "none"}).status_code == 402


@pytest.mark.parametrize("reason, expected", [("archive", 422), ("cancel", 402)])
def test_change_before_insert_is_atomic(coach, reason, expected):
    from sqlalchemy import event

    client, db, actor, _ = coach
    source = published(client)
    blocks.support.identity.member(coach)
    draft, block = base(client)
    committed = []

    def change_source(conn, cursor, statement, parameters, context, executemany):
        if "INSERT INTO studio.program_exercises " not in statement or committed:
            return
        with db.begin() as writer:
            if reason == "archive":
                writer.execute(
                    text("UPDATE studio.exercises SET archived_at=now() WHERE id=:e"),
                    {"e": source["exercise_id"]},
                )
            else:
                writer.execute(
                    text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
                    {"id": actor},
                )
        committed.append(True)

    event.listen(db, "before_cursor_execute", change_source)
    try:
        result = client.post(url(block), json=body(source))
    finally:
        event.remove(db, "before_cursor_execute", change_source)
    assert committed == [True]
    assert result.status_code == expected
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT row_version FROM studio.program_versions WHERE id=:v"),
                {"v": draft["version_id"]},
            )
            == 3
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.program_exercises WHERE workout_block_id=:id"),
                {"id": block["id"]},
            )
            == 0
        )
