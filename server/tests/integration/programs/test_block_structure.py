"""Blocks inherit authorization and publication status from one version."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from server.tests.integration.programs import test_workout_structure as support
from server.tests.support.actors import role_session

database_engine = support.database_engine
storage_db = support.storage_db
flow = support.flow
device = support.device
coach = support.coach
BODY = {
    "expected_revision": 2,
    "block_kind": "warmup",
    "title": {"uk": "Розминка", "en": "Warm-up"},
}


def base(client):
    draft = support.identity.create(client)
    return draft, support.add(client, draft, 1)


def url(workout):
    return f"/api/program-workouts/{workout['id']}/blocks"


def add(client, workout, revision=2, kind="warmup"):
    result = client.post(
        url(workout), json={**BODY, "expected_revision": revision, "block_kind": kind}
    )
    assert result.status_code == 201
    assert (
        result.headers["cache-control"] == "no-store" and result.json()["revision"] == revision + 1
    )
    return result.json()


def test_block_belongs_to_workout(coach):
    client, db, _ = support.identity.member(coach)
    draft, workout = base(client)
    other, other_workout = base(client)
    block = add(client, workout)
    assert block["program_version_id"] == draft["version_id"]
    assert block["program_workout_id"] == workout["id"]
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        conn.execute(
            text("UPDATE studio.workout_blocks SET program_workout_id=:w WHERE id=:b"),
            {"w": other_workout["id"], "b": block["id"]},
        )
    assert error.value.orig.sqlstate == "23503"
    assert (
        client.post(
            url(workout), json={**BODY, "program_version_id": other["version_id"]}
        ).status_code
        == 422
    )
    with role_session(db, "studio_web", support.identity.USER) as session:
        assert (
            session.scalar(
                text("SELECT count(*) FROM studio.workout_blocks WHERE id=:b"), {"b": block["id"]}
            )
            == 0
        )
        assert (
            session.execute(
                text("UPDATE studio.workout_blocks SET block_kind='main' WHERE id=:b"),
                {"b": block["id"]},
            ).rowcount
            == 0
        )


def test_order_unique(coach):
    client, db, _, _ = coach
    draft, workout = base(client)
    blocks = [
        add(client, workout, i + 2, kind)
        for i, kind in enumerate(("warmup", "main", "cooldown", "custom"))
    ]
    assert [block["position"] for block in blocks] == [1, 2, 3, 4]
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        conn.execute(
            text("UPDATE studio.workout_blocks SET position=1 WHERE id=:id"),
            {"id": blocks[1]["id"]},
        )
    assert error.value.orig.sqlstate == "23505"
    block_path = "/api/workout-blocks/" + blocks[2]["id"]
    patch = {"expected_revision": 6, "title": {"uk": "Завершення", "en": "Finish"}}
    result = client.patch(block_path, json=patch)
    assert result.json() == {**blocks[2], "title": patch["title"], "revision": 7}
    assert client.patch(block_path, json=patch).status_code == 409
    assert (
        client.patch(block_path, json={"expected_revision": 7, "block_kind": "custom"}).json()[
            "title"
        ]
        == patch["title"]
    )
    assert client.get("/api/programs/" + draft["id"]).json()["revision"] == 8


def test_published_parent_guard(coach):
    client, db, actor, _ = coach
    draft, workout = base(client)
    block = add(client, workout)
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.program_versions SET publication_state='published',published_at=now(),published_by_user_id=:u WHERE id=:v"
            ),
            {"v": draft["version_id"], "u": actor},
        )
    assert (
        client.patch(
            "/api/workout-blocks/" + block["id"],
            json={"expected_revision": 3, "block_kind": "custom"},
        ).status_code
        == 409
    )
    assert client.post(url(workout), json={**BODY, "expected_revision": 3}).status_code == 409
    for sql in (
        "UPDATE studio.workout_blocks SET title=title WHERE id=:b",
        "DELETE FROM studio.workout_blocks WHERE id=:b",
        "INSERT INTO studio.workout_blocks(program_workout_id,program_version_id,position,block_kind,title) SELECT program_workout_id,program_version_id,2,block_kind,title FROM studio.workout_blocks WHERE id=:b",
    ):
        with pytest.raises(DBAPIError) as error, db.begin() as conn:
            conn.execute(text(sql), {"b": block["id"]})
        assert error.value.orig.sqlstate == "42501"


def test_invalid_block_and_expiry(coach):
    client, db, actor = support.identity.member(coach)
    _, workout = base(client)
    for invalid in [{"block_kind": "circuit"}, {"title": {"uk": "X"}}, {"position": 2}]:
        assert client.post(url(workout), json={**BODY, **invalid}).status_code == 422
    assert client.post(url({"id": uuid4()}), json=BODY).status_code == 404
    block = add(client, workout)
    path = "/api/workout-blocks/" + block["id"]
    for fields in (
        {},
        {"title": None},
        {"program_workout_id": str(uuid4())},
        {"block_kind": "main", "title": None},
    ):
        assert client.patch(path, json={"expected_revision": 3, **fields}).status_code == 422
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert (
        client.patch(path, json={"expected_revision": 3, "block_kind": "main"}).status_code == 402
    )


def test_concurrent_block_append(coach):
    client, db, _, _ = coach
    draft, workout = base(client)
    barrier = Barrier(2)

    def create(kind):
        barrier.wait(timeout=5)
        return client.post(url(workout), json={**BODY, "block_kind": kind}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, ("main", "warmup"))) == [201, 409]
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.workout_blocks WHERE program_version_id=:v"),
                {"v": draft["version_id"]},
            )
            == 1
        )
