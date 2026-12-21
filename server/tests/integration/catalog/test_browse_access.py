"""No mocks for catalogue rights, version selection, locale or cursor ordering."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from studio.accounts import roles

from server.tests.integration.catalog import test_exercise_publish as support
from server.tests.support.actors import role_session

database_engine = support.database_engine
storage_db = support.storage_db
flow = support.flow
device = support.device
coach = support.coach
ROOT = "/api/catalog/exercises"


def create_version(client, name, category=None):
    item = {
        **support.setup.DRAFT,
        "translations": [
            {"locale": "uk", "title": "Рух " + name, "instructions": "Підказка " + name},
            {"locale": "en", "title": "Move " + name, "instructions": "Hint " + name},
        ],
        "category_codes": [category] if category else [],
    }
    draft = support.setup.create(client, item)
    result = support.publish(client, draft, uuid4().hex)
    assert result.status_code == 201
    return draft


def subscribe(db, actor, plan):
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO studio.billing_customers (user_id,provider_customer_id) VALUES (:id,:provider)"
            ),
            {"id": actor, "provider": uuid4().hex},
        )
        conn.execute(
            text("""
INSERT INTO studio.subscriptions (user_id,provider_subscription_id,plan_code,status,current_period_start,current_period_end)
VALUES (:id,:provider,:plan,'active',now()-interval '1 hour',now()+interval '1 day')
"""),
            {"id": actor, "plan": plan, "provider": uuid4().hex},
        )


def test_search_pagination_stable(coach):
    client, db, _, _ = coach
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO studio.categories (code,names,sort_order) VALUES ('balance',jsonb_build_object('uk','Баланс','en','Balance'),1)"
            )
        )
    drafts = [create_version(client, "List" + str(i), "balance") for i in range(5)]
    create_version(client, "List6")
    # Filter by the frozen category, independent of later edits to the draft.
    assert (
        client.patch(
            f"{support.URL}/{drafts[0]['id']}", json={"expected_revision": 1, "category_codes": []}
        ).status_code
        == 200
    )
    params = {"query": "List", "limit": 2, "category": "balance"}
    ids = []
    for _ in range(3):
        response = client.get(ROOT, params=params)
        assert response.status_code == 200
        page = response.json()
        ids.extend(item["id"] for item in page["items"])
        if page["next"] is None:
            break
        params["cursor"] = page["next"]
    assert page["next"] is None
    assert ids == sorted(item["id"] for item in drafts)


@pytest.mark.parametrize("plan", ["essential", "plus", "pro", "pro-plus"])
def test_member_sees_published_only(coach, plan):
    client, db, actor, auth = coach
    draft = create_version(client, plan)
    private = support.setup.create(client)
    target = f"{ROOT}/{draft['id']}/versions/1"
    with db.begin() as conn:
        roles.revoke_coach(conn, auth, actor="operator")
    assert client.get(ROOT, params={"plan": plan}).status_code == 402
    with role_session(db, "studio_web", actor) as session:
        assert session.scalar(text("SELECT count(*) FROM studio.published_catalog")) == 0
    subscribe(db, actor, plan)
    response = client.get(ROOT)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert draft["id"] in response.text and private["id"] not in response.text
    assert str(actor) not in response.text
    assert client.get(target).status_code == 200
    assert client.get(ROOT + "?query=&category=&cursor=").json() == response.json()
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.subscriptions SET current_period_end=now()-interval '1 minute' WHERE user_id=:id"
            ),
            {"id": actor},
        )
    assert client.get(target).status_code == 402
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.subscriptions SET current_period_end=now()+interval '1 day' WHERE user_id=:id"
            ),
            {"id": actor},
        )
    assert client.get(f"{ROOT}/{private['id']}/versions/1").status_code == 404
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.exercises SET archived_at=now() WHERE id=:id"), {"id": draft["id"]}
        )
    assert draft["id"] not in client.get(ROOT).text
    assert client.get(target).status_code == 404
    with db.begin() as conn:
        conn.execute(
            text("UPDATE studio.subscriptions SET status='canceled' WHERE user_id=:id"),
            {"id": actor},
        )
    assert client.get(ROOT).status_code == 402
    assert client.get(target).status_code == 402


def test_query_is_parameterized(coach):
    client, _, _, _ = coach
    create_version(client, "safe")
    for needle in ("' OR true --", "%", "_"):
        assert client.get(ROOT, params={"query": needle}).json()["items"] == []


def test_localized_instruction(coach):
    client, _, _, _ = coach
    draft = create_version(client, "Old")
    translated = [
        {**t, "title": t["title"].replace("Old", "New"), "instructions": "New!"}
        for t in draft["translations"]
    ]
    result = client.patch(
        f"{support.URL}/{draft['id']}", json={"expected_revision": 1, "translations": translated}
    )
    assert result.status_code == 200
    assert support.publish(client, draft, uuid4().hex, 2).status_code == 201
    assert client.get(ROOT, params={"query": "Old"}).json()["items"] == []
    (item,) = client.get(ROOT, params={"query": "move new", "locale": "en"}).json()["items"]
    assert (
        client.get(ROOT, params={"query": "рух new", "locale": "uk"}).json()["items"][0]["id"]
        == draft["id"]
    )
    assert item["title"] == "Move New" and item["version_number"] == 2
    for language, value in (("uk", "Підказка Old"), ("en", "Hint Old")):
        path = f"{ROOT}/{draft['id']}/versions/"
        assert client.get(path + "1", params={"locale": language}).json()["instructions"] == value
        assert client.get(path + "2", params={"locale": language}).json()["instructions"] == "New!"
        assert client.get(path + "3").status_code == 404
