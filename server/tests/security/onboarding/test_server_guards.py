"""Guard integration on test-only commands. No new application API in S05-05."""

import re
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from studio.accounts import roles
from studio.auth.db_work import run_db
from studio.main import create_app

from server.tests.integration.database.test_auth_storage import (  # noqa: F401
    USER,
    database_engine,
    storage_db,
)
from server.tests.security.accounts import test_profile_preferences as support

flow = support.flow
device = support.device


def test_guest_dashboard_login():
    with TestClient(create_app({"app_env": "test"})) as client:
        response = client.get("/dashboard", follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/login"
        assert client.get("/api/me/profile").status_code == 401


def mount_probes(client):
    assert find_spec("studio.shared.authorization"), "missing server authorization policy"
    from studio.auth.dependencies import authenticated_actor
    from studio.shared.authorization import ResourceHidden, require_coach, require_paid_owner

    # Synthetic resources owned by two separate real profiles in storage_db.
    own, foreign = uuid4(), uuid4()
    owners = {own: UUID(client.get("/api/me/profile").json()["id"]), foreign: USER}

    @client.app.get("/coach")
    @client.app.get("/api/coach/probe")
    async def coach(request: Request):
        actor, transaction = await authenticated_actor(request, mutating=False)

        def check():
            with transaction(actor) as session:
                require_coach(session, actor)

        await run_db(check)
        return {"ok": True}

    @client.app.post("/api/probe/{resource}")
    async def paid(request: Request, resource: UUID):
        actor, transaction = await authenticated_actor(request, mutating=True)

        def check():
            with transaction(actor) as session:
                owner = owners.get(resource)
                if owner is None:
                    raise ResourceHidden
                require_paid_owner(
                    session, actor, owner, "training_write", ready=frozenset({"training_write"})
                )

        await run_db(check)
        return {"ok": True}

    return own, foreign


def test_foreign_resource_404(device):
    client = device[0]()
    _, foreign = mount_probes(client)
    own_id = client.get("/api/me/profile").json()["id"]
    for resource in (foreign, uuid4()):
        response = client.post(f"/api/probe/{resource}?plan=pro&role=coach&owner={own_id}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
        assert str(resource) not in response.text
        assert str(USER) not in response.text
        assert response.headers["cache-control"] == "no-store"


def test_paid_mutation_402(device):
    open_device, db, _ = device
    client = open_device()
    resource, foreign = mount_probes(client)
    owner = client.get("/api/me/profile").json()["id"]
    path = f"/api/probe/{resource}"
    assert client.post(path, headers={"X-CSRF-Token": "bad"}).status_code == 403
    response = client.post(path, json={"plan": "pro"})
    assert response.status_code == 402
    assert response.json()["error"]["code"] == "subscription_required"
    # Provider periods are UTC timestamps. A DB VM's now() may be ahead of
    # the application clock, making an immediate active period look future.
    start = datetime.now(UTC).replace(microsecond=0)
    day = timedelta(days=1)
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO studio.billing_customers (user_id, provider_customer_id) "
                "VALUES (:id, 'guard-customer')"
            ),
            {"id": owner},
        )
        conn.execute(
            text(
                "INSERT INTO studio.subscriptions (user_id,provider_subscription_id,"
                "plan_code,status,current_period_start,current_period_end) "
                "VALUES (:id,'guard-sub','essential','active',:start,:end)"
            ),
            {"id": owner, "start": start, "end": start + day},
        )
    assert client.post(path).status_code == 200
    assert client.post(f"/api/probe/{foreign}", json={"owner": owner}).status_code == 404
    for period_start in (start + day, start - day):
        with db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE studio.subscriptions SET current_period_start=:start,"
                    "current_period_end=:end WHERE user_id=:id"
                ),
                {"id": owner, "start": period_start, "end": period_start + day},
            )
        assert client.post(path).status_code == 402
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE studio.subscriptions SET status='canceled',"
                "current_period_start=:start,current_period_end=:end WHERE user_id=:id"
            ),
            {"id": owner, "start": start, "end": start + day},
        )
    assert client.post(path).status_code == 402


def test_coach_guard(device):
    open_device, db, auth_id = device
    client = open_device()
    mount_probes(client)
    for path in ("/coach", "/api/coach/probe"):
        assert client.get(path + "?role=coach").status_code == 403
    with db.begin() as conn:
        roles.grant_coach(conn, auth_id, actor="operator")
    assert client.get("/coach").status_code == 200
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    assert client.get("/api/coach/probe").status_code == 403


def test_header_actual_session(device):
    client = device[0]()
    assert "hidden" not in re.search(r"data-logout[^>]*", client.get("/login").text)[0]
    client.cookies.clear()
    client.cookies.set("__Host-studio_session", "forged")
    for path in ("/", "/login", "/plans", "/onboarding"):
        html = client.get(path).text
        assert "hidden" in re.search(r"data-logout[^>]*", html)[0]
        assert "hidden" not in re.search(r"data-login-link[^>]*", html)[0]
