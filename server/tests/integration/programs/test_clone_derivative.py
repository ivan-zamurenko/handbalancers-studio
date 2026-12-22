"""Private copies have distinct identities at every mutable layer."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.programs import test_publish_tree as pub
from server.tests.support.actors import role_session

database_engine = pub.database_engine
storage_db = pub.storage_db
flow = pub.flow
device = pub.device
coach = pub.coach
workouts = pub.t.p.blocks.support


def source(client, visibility="private", kind="regular"):
    exercise = pub.t.p.published(client)
    tree = workouts.identity.create(client, visibility=visibility, kind=kind)
    rev = 1
    for week in [1, 2]:
        workout = workouts.add(client, tree, rev, week_number=week)
        block = pub.t.p.blocks.add(client, workout, rev + 1)
        item = pub.t.p.add(client, block, exercise, rev + 2)
        assert (
            pub.t.put(client, item, [{**pub.t.REPS, "reps_max": week + 3}], rev + 3).status_code
            == 200
        )
        rev += 4
    assert pub.publish(client, tree, rev, uuid4().hex).status_code == 201
    return tree


def clone(client, tree, mode="new_revision"):
    return client.post(f"/api/program-versions/{tree['version_id']}/clone", json={"mode": mode})


def rows(db, tree):
    with db.connect() as c:
        return c.execute(
            text("""SELECT w.id,b.id,x.id,t.id,w.week_number,w.titles,b.title,x.exercise_version_id,t.reps_max
        FROM studio.program_workouts w JOIN studio.workout_blocks b ON b.program_workout_id=w.id
        JOIN studio.program_exercises x ON x.workout_block_id=b.id
        JOIN studio.program_set_targets t ON t.program_exercise_id=x.id
        WHERE w.program_version_id=:v ORDER BY w.week_number"""),
            {"v": tree["version_id"]},
        ).all()


def test_clone_new_ids(coach):
    client, db, _, _ = coach
    tree = source(client)
    saved = rows(db, tree)
    result = clone(client, tree)
    assert result.status_code == 201 and result.headers["cache-control"] == "no-store"
    draft = result.json()
    assert draft["id"] == tree["id"] and draft["version_id"] != tree["version_id"]
    assert (
        draft["version_number"] == 2
        and draft["revision"] == 11
        and draft["publication_state"] == "draft"
    )
    copies = rows(db, draft)
    assert len(copies) == len(saved) == 2
    assert [r[4:] for r in copies] == [r[4:] for r in saved]
    assert {i for r in saved for i in r[:4]}.isdisjoint(i for r in copies for i in r[:4])
    assert clone(client, tree).status_code == 409
    assert clone(client, draft).status_code == 404
    assert (
        pub.t.put(client, {"id": copies[0][2]}, [pub.t.REPS], draft["revision"]).status_code == 200
    )
    assert rows(db, tree) == saved


def test_derivative_private(coach):
    client, db, _, _ = coach
    tree = source(client, "catalog")
    private = source(client)
    saved = rows(db, tree)
    workouts.identity.support.subscribe(db, USER, "essential")
    from studio.programs import cloning
    from studio.shared.authorization import ResourceHidden

    def transaction(actor):
        return role_session(db, "studio_web", actor.user_id)

    for origin, mode in [(private, "private_derivative"), (tree, "new_revision")]:
        with pytest.raises(ResourceHidden):
            cloning.clone(
                transaction, Actor(USER), UUID(origin["version_id"]), cloning.Clone(mode=mode)
            )
    new = cloning.clone(
        transaction, Actor(USER), UUID(tree["version_id"]), cloning.Clone(mode="private_derivative")
    )
    assert new["id"] != UUID(tree["id"]) and new["visibility"] == "private"
    assert new["version_number"] == 1 and new["revision"] == 1
    assert [r[4:] for r in rows(db, new)] == [r[4:] for r in saved]
    with db.connect() as c:
        assert (
            c.scalar(
                text("SELECT owner_user_id FROM studio.programs WHERE id=:id"), {"id": new["id"]}
            )
            == USER
        )
    assert client.get(f"/api/programs/{new['id']}").status_code == 404
    assert rows(db, tree) == saved
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:u"), {"u": USER}
        )
    with role_session(db, "studio_web", USER) as denied:
        assert (
            denied.scalar(
                text("SELECT studio.clone_program(:v,'private_derivative')"),
                {"v": tree["version_id"]},
            )
            is None
        )


def test_source_link_retained(coach):
    client, db, _, _ = coach
    tree = source(client)
    new = clone(client, tree, "private_derivative")
    assert new.status_code == 201
    with db.connect() as c:
        assert c.scalar(
            text("SELECT source_program_version_id FROM studio.program_versions WHERE id=:v"),
            {"v": new.json()["version_id"]},
        ) == UUID(tree["version_id"])
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.programs SET archived_at=now() WHERE id=:p"), {"p": tree["id"]}
        )
    assert clone(client, tree, "private_derivative").status_code == 404


def test_clone_transactional(coach):
    client, db, actor, _ = coach
    tree = source(client)
    # Force the final copy step to fail in this transaction only.
    with db.connect() as conn, conn.begin():
        conn.execute(
            text(
                """ALTER TABLE studio.program_set_targets ADD CONSTRAINT injected_failure CHECK (reps_max<>5) NOT VALID"""
            )
        )
        before = conn.execute(
            text(
                "SELECT (SELECT count(*) FROM studio.programs), (SELECT count(*) FROM studio.program_versions)"
            )
        ).one()
        with pytest.raises(DBAPIError) as raised, conn.begin_nested():
            conn.execute(text("SET LOCAL ROLE studio_web"))
            conn.execute(
                text("SELECT set_config('studio.user_id',:actor,true)"), {"actor": str(actor)}
            )
            conn.execute(
                text("SELECT studio.clone_program(:v,'private_derivative')"),
                {"v": tree["version_id"]},
            )
        assert raised.value.orig.sqlstate == "23514"
        assert raised.value.orig.diag.constraint_name == "injected_failure"
        assert (
            conn.execute(
                text(
                    "SELECT (SELECT count(*) FROM studio.programs), (SELECT count(*) FROM studio.program_versions)"
                )
            ).one()
            == before
        )
        conn.rollback()


def test_one_unpublished_revision(coach):
    client, _, _, _ = coach
    tree = source(client)
    barrier = Barrier(2, timeout=10)

    def attempt(_):
        barrier.wait()
        return clone(client, tree).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [201, 409]


def test_stale_tab_cannot_rename_new_revision(coach):
    client, db, _, _ = coach
    tree = source(client)
    draft = clone(client, tree).json()
    stale = client.patch(
        f"/api/programs/{tree['id']}", json={"expected_revision": 1, "title": "Stale tab"}
    )
    assert stale.status_code == 409
    assert client.get(f"/api/programs/{tree['id']}").json()["title"] == tree["title"]
    assert draft["revision"] == pub.state(db, tree).row_version + 1
