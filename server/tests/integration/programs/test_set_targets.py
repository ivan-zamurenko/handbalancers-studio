"""Prescribed ranges are synthetic author input and never create actuals."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from server.tests.integration.programs import test_prescriptions as p
from server.tests.support.actors import role_session

database_engine = p.database_engine
storage_db = p.storage_db
flow = p.flow
device = p.device
coach = p.coach

REPS = {"set_number": 1, "side": "none", "reps_min": 1, "reps_max": 3, "rest_ms": 1000}
HOLD = {
    "set_number": 1,
    "side": "none",
    "duration_ms_min": 1500,
    "duration_ms_max": 2500,
    "rest_ms": 0,
}


def setup_target(coach, kind="reps", mode="none", member=False):
    client, _, _, _ = coach
    draft = p.catalog.setup.create(client, {**p.catalog.setup.DRAFT, "tracking_kind": kind})
    src = p.catalog.publish(client, draft, uuid4().hex).json()
    if member:
        p.blocks.support.identity.member(coach)
    tree, block = p.base(client)
    result = client.post(
        p.url(block),
        json={
            "expected_revision": 3,
            "exercise_id": draft["id"],
            "exercise_version_id": src["id"],
            "side_mode": mode,
        },
    )
    assert result.status_code == 201
    return tree, result.json()


def path(item):
    return f"/api/program-exercises/{item['id']}/targets"


def put(client, item, targets, rev=4):
    return client.put(path(item), json={"targets": targets, "expected_revision": rev})


@pytest.mark.parametrize(
    "kind,goal", [("reps", REPS), ("duration", HOLD), ("reps_load", {**REPS, "load_kg": "2.75"})]
)
def test_valid_target_range(coach, kind, goal):
    client, db, _, _ = coach
    tree, item = setup_target(coach, kind)
    for invalid in [
        {**goal, "rest_ms": -1},
        {**goal, "set_number": 0},
        {**goal, "side": "right"},
        {**goal, "rest_ms": True},
        {**goal, "tracking_kind": "reps"},
        {**goal, "actual": 2},
        {**goal, "reps_min": 99},
        {**goal, "duration_ms_min": 9999},
        {**goal, "load_kg": "0"},
        {**goal, "load_kg": "1e9999"},
        {**goal, "reps_min": 0},
        {**goal, "duration_ms_min": 0},
        {k: v for k, v in goal.items() if not k.endswith("_max")},
        HOLD if kind != "duration" else REPS,
    ]:
        assert put(client, item, [invalid]).status_code == 422
    response = put(client, item, [goal])
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store" and response.json()["revision"] == 5
    target = response.json()["targets"][0]
    assert target["tracking_kind"] == kind and all(target[k] == v for k, v in goal.items())
    assert put(client, item, [goal]).status_code == 409
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT row_version FROM studio.program_versions WHERE id=:id"),
                {"id": tree["version_id"]},
            )
            == 5
        )


def test_set_slot_unique(coach):
    client, db, actor, _ = coach
    _, item = setup_target(coach, mode="per_side")
    left = {**REPS, "side": "left"}
    right = {**REPS, "side": "right"}
    assert put(client, item, [left, left]).status_code == 422
    assert put(client, item, [left, right]).status_code == 200
    assert put(client, item, [left, {**right, "reps_min": 4}], 5).status_code == 422
    with db.connect() as conn:
        assert conn.execute(
            text(
                "SELECT side FROM studio.program_set_targets WHERE program_exercise_id=:id ORDER BY side"
            ),
            {"id": item["id"]},
        ).scalars().all() == ["left", "right"]
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        # Even the operator needs the real author context for published_catalog.
        conn.execute(
            text("SELECT set_config('studio.user_id', :actor, true)"), {"actor": str(actor)}
        )
        conn.execute(
            text(
                "UPDATE studio.program_set_targets SET side='right' WHERE program_exercise_id=:id"
            ),
            {"id": item["id"]},
        )
    assert error.value.orig.sqlstate == "23505"
    patch = path(item).removesuffix("/targets")
    assert (
        client.patch(patch, json={"side_mode": "none", "expected_revision": 5}).status_code == 409
    )
    assert put(client, item, [], 5).status_code == 200
    assert (
        client.patch(patch, json={"side_mode": "none", "expected_revision": 6}).status_code == 200
    )


def test_rest_not_actual_result(coach):
    client, db, actor, _ = coach
    _, item = setup_target(coach, kind="duration", mode="bilateral", member=True)
    target = put(client, item, [{**HOLD, "side": "both", "rest_ms": 30000}]).json()["targets"][0]
    assert target["duration_ms_max"] == 2500 and target["rest_ms"] == 30000
    assert not ({"actual", "completed", "status", "duration_ms"} & target.keys())
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert put(client, item, [], 5).status_code == 402
    with pytest.raises(DBAPIError) as error, role_session(db, "studio_web", actor) as session:
        session.execute(
            text("DELETE FROM studio.program_set_targets WHERE program_exercise_id=:id"),
            {"id": item["id"]},
        )
    assert error.value.orig.sqlstate == "42501"


def test_foreign_prescription_denied(coach):
    client, db, actor, _ = coach
    tree, item = setup_target(coach)
    _, other = setup_target(coach)
    assert put(client, {"id": uuid4()}, [REPS]).status_code == 404
    assert put(client, item, [{**REPS, "program_exercise_id": other["id"]}]).status_code == 422
    assert put(client, item, [REPS]).status_code == 200
    with pytest.raises(IntegrityError) as error, db.begin() as conn:
        # Even the operator needs the real author context for published_catalog.
        conn.execute(
            text("SELECT set_config('studio.user_id', :actor, true)"), {"actor": str(actor)}
        )
        conn.execute(
            text(
                "UPDATE studio.program_set_targets SET program_exercise_id=:o WHERE program_exercise_id=:i"
            ),
            {"o": other["id"], "i": item["id"]},
        )
    assert error.value.orig.sqlstate == "23503"
    with role_session(db, "studio_web", p.catalog.setup.storage.USER) as session:
        assert (
            session.scalar(
                text(
                    "SELECT count(*) FROM studio.program_set_targets WHERE program_exercise_id=:id"
                ),
                {"id": item["id"]},
            )
            == 0
        )
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.program_versions SET publication_state='published',published_at=now(),published_by_user_id=:u WHERE id=:v"
            ),
            {"v": tree["version_id"], "u": actor},
        )
    assert put(client, item, [], 5).status_code == 409


def test_incompatible_source_denied_in_database(coach):
    _, db, actor, _ = coach
    tree, item = setup_target(coach)
    for side, kind in [("none", "duration"), ("left", "reps")]:
        with pytest.raises(IntegrityError) as err, role_session(db, "studio_web", actor) as session:
            session.execute(
                text("""INSERT INTO studio.program_set_targets
(program_exercise_id, program_version_id,set_number,side,tracking_kind,reps_min,reps_max,duration_ms_min,duration_ms_max,rest_ms)
VALUES (:e,:v,1,:s,:k,:a,:a,:d,:d,0)"""),
                {
                    "e": item["id"],
                    "v": tree["version_id"],
                    "s": side,
                    "k": kind,
                    "a": 1 if kind == "reps" else None,
                    "d": 1 if kind == "duration" else None,
                },
            )
        assert err.value.orig.sqlstate == "23514"


def test_replace_atomic(coach):
    client, db, _, _ = coach
    _, item = setup_target(coach)
    assert put(client, item, [REPS]).status_code == 200
    barrier = Barrier(2)

    def replace(number):
        barrier.wait(timeout=5)
        return put(client, item, [{**REPS, "reps_max": number}], 5)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(replace, [4, 5]))
    assert sorted(x.status_code for x in results) == [200, 409]
    saved = next(r for r in results if r.status_code == 200).json()["targets"][0]
    with db.connect() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT reps_max FROM studio.program_set_targets WHERE program_exercise_id=:id"
                ),
                {"id": item["id"]},
            ).scalar_one()
            == saved["reps_max"]
        )


def test_archived_source_is_clearable(coach):
    client, db, _, _ = coach
    _, item = setup_target(coach)
    assert put(client, item, [REPS]).status_code == 200
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.exercises SET archived_at=now() WHERE id=:e"),
            {"e": item["exercise_id"]},
        )
    assert put(client, item, [REPS], 5).status_code == 422
    assert put(client, item, [], 5).json() == {"targets": [], "revision": 6}
    assert (
        client.patch(
            path(item).removesuffix("/targets"),
            json={"expected_revision": 6, "side_mode": "per_side"},
        ).status_code
        == 200
    )


def test_archival_during_replace_preserves_targets(coach):
    from sqlalchemy import event

    client, db, _, _ = coach
    tree, item = setup_target(coach)
    saved = put(client, item, [REPS]).json()["targets"][0]
    committed = []

    def archive(conn, cursor, statement, parameters, context, executemany):
        if "INSERT INTO studio.program_set_targets " not in statement or committed:
            return
        with db.begin() as writer:
            writer.execute(
                text("UPDATE studio.exercises SET archived_at=now() WHERE id=:e"),
                {"e": item["exercise_id"]},
            )
        committed.append(True)

    event.listen(db, "before_cursor_execute", archive)
    try:
        result = put(client, item, [{**REPS, "reps_max": 10}], 5)
    finally:
        event.remove(db, "before_cursor_execute", archive)
    assert committed == [True]
    assert result.status_code == 422
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT row_version FROM studio.program_versions WHERE id=:id"),
                {"id": tree["version_id"]},
            )
            == 5
        )
        assert (
            conn.scalar(
                text("SELECT reps_max FROM studio.program_set_targets WHERE id=:id"),
                {"id": saved["id"]},
            )
            == 3
        )
