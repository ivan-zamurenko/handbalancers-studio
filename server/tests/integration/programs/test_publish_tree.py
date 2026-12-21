"""Publish an entire authored tree or leave the revision untouched."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from server.tests.integration.programs import test_set_targets as t
from server.tests.support.actors import role_session

database_engine = t.database_engine
storage_db = t.storage_db
flow = t.flow
device = t.device
coach = t.coach


def url(tree):
    return f"/api/program-versions/{tree['version_id']}/publish"


def publish(client, tree, rev=5, key="publish"):
    return client.post(url(tree), headers={"Idempotency-Key": key}, json={"expected_revision": rev})


def complete(coach, *, member=False):
    tree, item = t.setup_target(coach, member=member)
    assert t.put(coach[0], item, [t.REPS]).status_code == 200
    return tree, item


def state(db, tree):
    with db.connect() as conn:
        return conn.execute(
            text("""SELECT publication_state,row_version,translations_snapshot,published_by_user_id
                    FROM studio.program_versions WHERE id=:id"""),
            {"id": tree["version_id"]},
        ).one()


def test_empty_program_rejected(coach):
    client, db, _, _ = coach
    # A missing instruction fails at the source, before a version can be pinned.
    source = t.p.catalog.setup
    uk, en = source.DRAFT["translations"]
    for translations in [[{**uk, "instructions": " "}, en], [uk, {**en, "instructions": ""}]]:
        invalid = {**source.DRAFT, "translations": translations}
        assert client.post(source.URL, json=invalid).status_code == 422
    empty = t.p.blocks.support.identity.create(client)
    workout, _ = t.p.blocks.base(client)
    block, _ = t.p.base(client)
    tree, item = t.setup_target(coach)
    for rev, draft in enumerate([empty, workout, block, tree], 1):
        assert publish(client, draft, rev).status_code == 422
        assert state(db, draft) == ("draft", rev, {}, None)
    assert t.put(client, item, [t.REPS]).status_code == 200
    assert publish(client, tree).status_code == 201


def test_archived_exercise_rejected(coach):
    client, db, _, _ = coach
    tree, item = complete(coach)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.exercises SET archived_at=now() WHERE id=:id"),
            {"id": item["exercise_id"]},
        )
    assert publish(client, tree).status_code == 422
    assert state(db, tree) == ("draft", 5, {}, None)


def test_child_write_blocked_sql(coach):
    client, db, actor, _ = coach
    tree, _ = complete(coach, member=True)
    assert publish(client, tree).status_code == 201
    params = {"v": tree["version_id"]}
    for sql in [
        "UPDATE studio.program_workouts SET position=7 WHERE program_version_id=:v",
        "UPDATE studio.workout_blocks SET block_kind='cooldown' WHERE program_version_id=:v",
        "UPDATE studio.program_exercises SET side_mode='bilateral' WHERE program_version_id=:v",
        "DELETE FROM studio.program_set_targets WHERE program_version_id=:v",
    ]:
        with role_session(db, "studio_web", actor) as session:
            assert session.execute(text(sql), params).rowcount == 0
    with pytest.raises(DBAPIError) as raised, role_session(db, "studio_web", actor) as session:
        session.execute(
            text("""INSERT INTO studio.program_workouts
            (program_version_id,week_number,position,titles,planned_minutes,standalone_allowed)
            SELECT program_version_id,week_number,5,titles,planned_minutes,standalone_allowed
            FROM studio.program_workouts WHERE program_version_id=:v"""),
            params,
        )
    assert raised.value.orig.sqlstate == "42501"
    for sql in [
        "UPDATE studio.program_versions SET row_version=7 WHERE id=:v",
        "DELETE FROM studio.program_versions WHERE id=:v",
        "DELETE FROM studio.program_set_targets WHERE program_version_id=:v",
    ]:
        with pytest.raises(DBAPIError) as raised, db.begin() as writer:
            writer.execute(text(sql), params)
        assert raised.value.orig.sqlstate == "42501"
    assert state(db, tree) == ("published", 6, {"title": tree["title"]}, actor)


def test_concurrent_edit_publish(coach):
    client, db, _, _ = coach
    tree, item = complete(coach)
    barrier = Barrier(2, timeout=10)

    def race(action):
        barrier.wait()
        if action == "publish":
            return publish(client, tree).status_code
        return t.put(client, item, [{**t.REPS, "reps_max": 8}], 5).status_code

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(race, ["publish", "edit"]))
    assert result in ([201, 409], [409, 200])
    published = result[0] == 201
    assert state(db, tree)[:2] == ("published" if published else "draft", 6)
    with db.connect() as conn:
        assert conn.execute(
            text("""SELECT reps_max FROM studio.program_set_targets
                                     WHERE program_version_id=:v"""),
            {"v": tree["version_id"]},
        ).scalars().all() == ([3] if published else [8])


def test_retry_publish_same_version(coach):
    client, db, actor, _ = coach
    tree, _ = complete(coach, member=True)
    for headers in [[], [("Idempotency-Key", "a"), ("Idempotency-Key", "b")]]:
        assert (
            client.post(url(tree), json={"expected_revision": 5}, headers=headers).status_code
            == 422
        )
    barrier = Barrier(2, timeout=10)

    def retry(_):
        barrier.wait()
        return publish(client, tree)

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(retry, range(2))
    assert first.status_code == second.status_code == 201
    assert first.headers["cache-control"] == "no-store"
    assert (
        first.json()
        == second.json()
        == {"version_id": tree["version_id"], "revision": 6, "publication_state": "published"}
    )
    assert publish(client, tree, 6).status_code == 409
    assert publish(client, tree, 6, "different").status_code == 409
    assert publish(client, {"version_id": str(uuid4())}).status_code == 404
    assert state(db, tree) == ("published", 6, {"title": tree["title"]}, actor)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert publish(client, tree).status_code == 402


def test_database_function_enforces_ownership_subscription_and_revision(coach):
    client, db, actor, _ = coach
    tree, _ = complete(coach, member=True)
    params = {"v": tree["version_id"]}
    query = text("SELECT studio.publish_program_version(:v,:revision)")
    for user, revision in [(uuid4(), 5), (None, 5), (actor, 4)]:
        with role_session(db, "studio_web", user) as session:
            assert session.scalar(query, {**params, "revision": revision}) == "stale"
    for role in ["studio_worker", "studio_auth_runtime"]:
        with pytest.raises(DBAPIError) as error, role_session(db, role, actor) as session:
            session.scalar(query, {**params, "revision": 5})
        assert error.value.orig.sqlstate == "42501"
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    with role_session(db, "studio_web", actor) as session:
        assert session.scalar(query, {**params, "revision": 5}) == "stale"
    assert publish(client, tree).status_code == 402
    assert state(db, tree) == ("draft", 5, {}, None)
