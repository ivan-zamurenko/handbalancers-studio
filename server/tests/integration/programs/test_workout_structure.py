"""Week order, draft locking, paid access and rejection of partial/mixed lists."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from server.tests.integration.programs import test_program_identity as identity
from server.tests.support.actors import role_session

database_engine = identity.database_engine
storage_db = identity.storage_db
flow = identity.flow
device = identity.device
coach = identity.coach

BODY = {
    "week_number": 1,
    "titles": {"uk": "Самостійне заняття", "en": "Standalone session"},
    "planned_minutes": 20,
    "standalone_allowed": False,
    "expected_revision": 1,
}


def url(draft):
    return f"/api/program-versions/{draft['version_id']}"


def add(client, draft, rev, **changes):
    response = client.post(
        url(draft) + "/workouts", json={**BODY, "expected_revision": rev, **changes}
    )
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["revision"] == rev + 1
    return result


def order(db, draft):
    with db.connect() as conn:
        return [
            tuple(row)
            for row in conn.execute(
                text(
                    "SELECT id::text,week_number,position FROM studio.program_workouts WHERE program_version_id=:v ORDER BY week_number,position"
                ),
                {"v": draft["version_id"]},
            )
        ]


def test_create_ordered_workout(coach):
    client, db, _ = identity.member(coach)
    draft = identity.create(client)
    a = add(client, draft, 1)
    b = add(client, draft, 2, week_number=2)
    c = add(client, draft, 3)
    assert a["position"] == b["position"] == 1
    assert c["position"] == 2
    assert order(db, draft) == [(a["id"], 1, 1), (c["id"], 1, 2), (b["id"], 2, 1)]
    with pytest.raises(IntegrityError), db.begin() as conn:
        conn.execute(
            text("UPDATE studio.program_workouts SET position=1 WHERE id=:id"), {"id": c["id"]}
        )
    assert client.post(url(draft) + "/workouts", json=BODY).status_code == 409


def test_reorder_atomic(coach):
    client, db, _, _ = coach
    draft = identity.create(client, visibility="catalog")
    a, b, c = [add(client, draft, i)["id"] for i in (1, 2, 3)]
    d = add(client, draft, 4, week_number=2)["id"]
    other = add(client, identity.create(client), 1)["id"]
    path = url(draft) + "/workout-order"
    before = order(db, draft)
    for ids in ([], [b, a], [b, c, b], [a, b, d], [a, c, other], [c, b, str(uuid4())]):
        assert client.put(path, json={"ids": ids, "expected_revision": 5}).status_code == 422
        assert order(db, draft) == before
    change = {"ids": [c, a, b], "expected_revision": 5}
    response = client.put(path, json=change)
    assert response.status_code == 200 and response.json() == {"ids": [c, a, b], "revision": 6}
    assert order(db, draft) == [(c, 1, 1), (a, 1, 2), (b, 1, 3), (d, 2, 1)]
    assert client.put(path, json=change).status_code == 409
    assert client.get(f"/api/programs/{draft['id']}").json()["revision"] == 6


def test_foreign_version_denied(coach):
    client, db, actor = identity.member(coach)
    mine = identity.create(client)
    with db.begin() as conn:
        pid = conn.scalar(
            text(
                "INSERT INTO studio.programs(owner_user_id,title,kind,visibility) VALUES (:u,'x','regular','private') RETURNING id"
            ),
            {"u": identity.USER},
        )
        version = conn.scalar(
            text(
                "INSERT INTO studio.program_versions(program_id,version_number,created_by_user_id,created_actor_type) VALUES (:p,1,:u,'member') RETURNING id"
            ),
            {"p": pid, "u": identity.USER},
        )
    path = f"/api/program-versions/{version}"
    assert client.post(path + "/workouts", json=BODY).status_code == 404
    assert (
        client.put(
            path + "/workout-order", json={"ids": [str(uuid4())], "expected_revision": 1}
        ).status_code
        == 404
    )
    with pytest.raises(DBAPIError) as error, role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.program_workouts(program_version_id, week_number,position,titles,planned_minutes,standalone_allowed) VALUES(:v,1,1,jsonb_build_object('uk','X','en','Y'),20,false)"
            ),
            {"v": version},
        )
    assert error.value.orig.sqlstate == "42501"
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert client.post(url(mine) + "/workouts", json=BODY).status_code == 402
    # UPDATE privilege on the draft is required by the invoker trigger.
    with pytest.raises(DBAPIError) as error, role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.program_workouts(program_version_id, week_number,position,titles,planned_minutes,standalone_allowed) VALUES(:v,1,1,jsonb_build_object('uk','X','en','Y'),20,false)"
            ),
            {"v": mine["version_id"]},
        )
    assert error.value.orig.sqlstate == "42501"
    assert order(db, mine) == []


def test_standalone_explicit(coach):
    client, db, _ = identity.member(coach)
    draft = identity.create(client)
    path = url(draft) + "/workouts"
    missing = {k: v for k, v in BODY.items() if k != "standalone_allowed"}
    for invalid in [
        missing,
        {**BODY, "standalone_allowed": 1},
        {**BODY, "planned_minutes": 0},
        {**BODY, "week_number": 0},
        {**BODY, "titles": {"en": " "}},
        {**BODY, "position": 1},
    ]:
        assert client.post(path, json=invalid).status_code == 422
    assert add(client, draft, 1)["standalone_allowed"] is False
    assert add(client, draft, 2, standalone_allowed=True)["standalone_allowed"] is True
    with db.connect() as conn:
        assert conn.execute(
            text(
                "SELECT standalone_allowed FROM studio.program_workouts WHERE program_version_id=:v ORDER BY position"
            ),
            {"v": draft["version_id"]},
        ).scalars().all() == [False, True]


def test_concurrent_append(device):
    open_device, db, _ = device
    devices = [open_device(), open_device()]
    actor = UUID(devices[0].get("/api/me/profile").json()["id"])
    identity.support.subscribe(db, actor, "plus")
    draft = identity.create(devices[0])
    barrier = Barrier(2)

    def append(client):
        barrier.wait(timeout=5)
        return client.post(url(draft) + "/workouts", json=BODY).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(append, devices)) == [201, 409]
    assert len(order(db, draft)) == 1


def test_published_denies_children(coach):
    client, db, actor, _ = coach
    draft = identity.create(client)
    existing = add(client, draft, 1)
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.program_versions SET publication_state='published',published_at=now(),published_by_user_id=:u WHERE id=:v"
            ),
            {"v": draft["version_id"], "u": actor},
        )
    with role_session(db, "studio_web", actor) as session:
        assert (
            session.execute(
                text("UPDATE studio.program_workouts SET position=2 WHERE id=:id"),
                {"id": existing["id"]},
            ).rowcount
            == 0
        )
    assert (
        client.post(url(draft) + "/workouts", json={**BODY, "expected_revision": 2}).status_code
        == 409
    )
    with pytest.raises(DBAPIError) as error, db.begin() as conn:
        conn.execute(
            text("UPDATE studio.program_workouts SET position=2 WHERE id=:id"),
            {"id": existing["id"]},
        )
    assert error.value.orig.sqlstate == "42501"
