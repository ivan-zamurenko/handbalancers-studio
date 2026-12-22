"""A public selection contains only released, active catalogue snapshots."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor

from server.tests.integration.database.test_auth_storage import USER
from server.tests.integration.programs import test_clone_derivative as copies
from server.tests.support.actors import role_session

database_engine = copies.database_engine
storage_db = copies.storage_db
flow = copies.flow
device = copies.device
coach = copies.coach
SHARED = "/api/catalog/programs"
MINE = "/api/me/programs"


def url(tree):
    return f"/api/program-versions/{tree['version_id']}/tree"


def test_all_tiers_same_shared_catalog(coach):
    client, db, actor, _ = coach
    shared = copies.source(client, "catalog")
    draft = copies.clone(client, shared).json()
    assert (
        client.patch(
            f"/api/programs/{draft['id']}",
            json={"expected_revision": draft["revision"], "title": "new private name"},
        ).status_code
        == 200
    )
    copies.workouts.identity.member(coach, "essential")
    for code in ("essential", "plus", "pro", "pro-plus"):
        with db.begin() as writer:
            writer.execute(
                text("UPDATE studio.subscriptions SET plan_code=:code WHERE user_id=:id"),
                {"id": actor, "code": code},
            )
        result = client.get(SHARED)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        item = next(i for i in result.json()["items"] if i["id"] == shared["id"])
        assert item["title"] == shared["title"] and item["version_id"] == shared["version_id"]
        assert item["workout_count"] == 2 and item["week_count"] == 2
        assert "new private name" not in result.text
        assert client.get(url(draft)).status_code == 404
        visible = client.get(url(shared))
        assert visible.status_code == 200 and str(actor) not in visible.text
        workouts = visible.json()["workouts"]
        assert [w["week_number"] for w in workouts] == [1, 2]
        for week, w in enumerate(workouts, 1):
            exercise = w["blocks"][0]["exercises"][0]
            assert exercise["targets"][0]["reps_max"] == week + 3
            assert (
                exercise["translations"]["uk"]["instructions"]
                and exercise["translations"]["en"]["title"]
            )
            assert exercise["demo"] == {"status": "unavailable"}
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    for path in [SHARED, MINE, url(shared)]:
        assert client.get(path).status_code == 402


def test_private_isolation(coach):
    client, db, _, _ = coach
    private = copies.source(client)
    draft = copies.workouts.identity.create(client, title="Only me")
    assert client.get(url(draft)).json()["workouts"] == []
    assert private["id"] not in client.get(SHARED).text
    assert private["id"] in client.get(MINE).text
    assert client.get(MINE, params={"query": "Only me"}).json()["items"][0]["id"] == draft["id"]
    copies.workouts.identity.support.subscribe(db, USER, "plus")
    from studio.programs import queries

    def transaction(actor):
        return role_session(db, "studio_web", actor.user_id)

    for tree in (draft, private):
        with pytest.raises(ResourceHidden):
            queries.tree(transaction, Actor(USER), UUID(tree["version_id"]))
    with role_session(db, "studio_web", USER) as web:
        for view in ["available_program_versions", "available_program_rows"]:
            assert not web.scalar(
                text(f"SELECT count(*) FROM studio.{view} WHERE version_id=:v"),
                {"v": private["version_id"]},
            )
    assert client.get(url({"version_id": uuid4()})).status_code == 404


def test_archived_not_new_selection_and_history_source_unchanged(coach):
    client, db, actor, _ = coach
    tree = copies.source(client, "catalog")
    original = copies.rows(db, tree)
    assert tree["id"] in client.get(SHARED).text
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.programs SET archived_at=now() WHERE id=:p"), {"p": tree["id"]}
        )
    assert tree["id"] not in client.get(SHARED).text
    assert client.get(url(tree)).status_code == 404
    assert copies.rows(db, tree) == original
    assert copies.pub.state(db, tree) == ("published", 10, {"title": tree["title"]}, actor)


def test_paging_and_exact_release(coach):
    client, _, _, _ = coach
    trees = [copies.workouts.identity.create(client, title="Library " + str(i)) for i in range(3)]

    def page(cursor=None):
        params = {"query": "Library ", "limit": 2}
        if cursor:
            params["cursor"] = cursor
        return client.get(MINE, params=params).json()

    first = page()
    second = page(first["next"])
    assert second["next"] is None
    assert [i["id"] for i in first["items"] + second["items"]] == sorted(t["id"] for t in trees)
    assert client.get(MINE, params={"limit": 101}).status_code == 422
    assert client.get("/programs").status_code == 200
    for program, path in [("", "new"), (trees[0]["id"], f"{trees[0]['id']}/edit")]:
        result = client.get("/programs/" + path)
        assert result.status_code == 200
        assert result.headers["cache-control"] == "no-store"
        assert f'data-builder="{program}"' in result.text
        assert "Library " not in result.text


def test_one_database_row_per_prescription(coach):
    client, db, actor, _ = coach
    draft, item = copies.pub.t.setup_target(coach)
    targets = [{**copies.pub.t.REPS, "set_number": i} for i in range(1, 51)]
    assert copies.pub.t.put(client, item, targets).status_code == 200
    with role_session(db, "studio_web", actor) as web:
        assert (
            web.scalar(
                text("SELECT count(*) FROM studio.available_program_rows WHERE version_id=:v"),
                {"v": draft["version_id"]},
            )
            == 1
        )
    response = client.get(url(draft))
    saved = response.json()["workouts"][0]["blocks"][0]["exercises"][0]["targets"]
    assert [t["set_number"] for t in saved] == list(range(1, 51))


def test_draft_review_reports_archived_version_without_changing_snapshot(coach):
    client, db, _, _ = coach
    draft = copies.clone(client, copies.source(client, "catalog")).json()

    def item():
        return client.get(url(draft)).json()["workouts"][0]["blocks"][0]["exercises"][0]

    before = item()
    assert before["available"] is True
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.exercises SET archived_at=now() WHERE id=:id"),
            {"id": before["exercise_id"]},
        )
    assert item() == {**before, "available": False}
