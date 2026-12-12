"""Portal sessions are bound to the authenticated local customer, never browser input."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from studio.billing.checkout import BillingRateLimited, CheckoutService
from studio.billing.portal import create_portal
from studio.billing.stripe_gateway import BillingUnavailable
from studio.shared.context import Actor

from server.tests.integration.billing.test_checkout_attempts import Provider
from server.tests.integration.database.test_auth_storage import (  # noqa: F401
    USER,
    database_engine,
    storage_db,
)
from server.tests.security.accounts import test_profile_preferences as support
from server.tests.support.actors import role_session

flow = support.flow
device = support.device


def test_portal_owner_and_return_allowlist(device):
    open_device, db, auth_id = device
    client = open_device()
    provider = Provider()
    calls = []

    def portal(customer_id, return_url):
        calls.append((customer_id, return_url))
        return "https://billing.stripe.com/p/session/test_synthetic"

    provider.create_portal = portal
    client.app.state.checkout_service = CheckoutService(
        transaction=lambda: role_session(db, "studio_worker"),
        web_transaction=client.app.state.web_transaction,
        gateway=provider,
        origin=str(client.base_url).rstrip("/"),
    )
    result = client.post("/api/billing-portal", json={})
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "checkout_required"
    assert calls == []
    with db.begin() as c:
        c.execute(
            text(
                "INSERT INTO studio.billing_customers(user_id,provider_customer_id) SELECT id,'cus_portal_owner' FROM studio.users WHERE auth_user_id=:a"
            ),
            {"a": auth_id},
        )
    try:
        for injection in (
            {"customer_id": "cus_foreign"},
            {"return_url": "https://foreign.test"},
            {"cancel": True},
        ):
            assert client.post("/api/billing-portal", json=injection).status_code == 422
        assert (
            client.post("/api/billing-portal", json={}, headers={"X-CSRF-Token": "bad"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/billing-portal", json={}, headers={"Origin": "https://foreign.test"}
            ).status_code
            == 403
        )
        response = client.post("/api/billing-portal", json={})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["url"].startswith("https://billing.stripe.com/")
        assert calls == [("cus_portal_owner", str(client.base_url).rstrip("/") + "/subscription")]
        with db.connect() as c:
            assert c.scalar(text("SELECT count(*) FROM studio.subscriptions")) == 0
        client.cookies.clear()
        assert client.post("/api/billing-portal", json={}).status_code == 401
    finally:
        with db.begin() as c:
            c.execute(
                text(
                    "DELETE FROM studio.billing_customers WHERE provider_customer_id='cus_portal_owner'"
                )
            )


def test_portal_budget_is_atomic_before_provider_calls(device):
    open_device, db, auth_id = device
    client = open_device()
    provider = Provider()
    calls = []

    def portal(customer, _return_url):
        calls.append(customer)
        return "https://billing.stripe.com/p/session/test_synthetic"

    provider.create_portal = portal
    client.app.state.checkout_service = CheckoutService(
        transaction=lambda: role_session(db, "studio_worker"),
        web_transaction=client.app.state.web_transaction,
        gateway=provider,
        origin=str(client.base_url).rstrip("/"),
    )
    with db.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO studio.billing_customers(user_id,provider_customer_id) "
                "SELECT id,'cus_portal_budget' FROM studio.users WHERE auth_user_id=:id"
            ),
            {"id": auth_id},
        )
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(
                pool.map(lambda _: client.post("/api/billing-portal", json={}), range(8))
            )
        assert sorted(response.status_code for response in responses) == [200] * 3 + [429] * 5
        assert len(calls) == 3
        for response in responses:
            if response.status_code == 429:
                assert response.headers["retry-after"] == "60"
                assert response.headers["cache-control"] == "no-store"
                assert response.json()["error"]["code"] == "rate_limited"
    finally:
        with db.begin() as connection:
            connection.execute(
                text(
                    "DELETE FROM studio.billing_customers WHERE provider_customer_id='cus_portal_budget'"
                )
            )


def test_portal_failure_spends_committed_budget_and_other_actor_is_independent(device):
    open_device, db, auth_id = device
    client = open_device()
    provider = Provider()
    calls = []

    def fail(customer, _return_url):
        # A separate transaction can lock the row: quota is committed before I/O.
        with db.begin() as connection:
            connection.execute(text("SET LOCAL lock_timeout='100ms'"))
            assert (
                connection.scalar(
                    text(
                        "SELECT portal_attempts FROM studio.billing_customers "
                        "WHERE provider_customer_id=:customer FOR UPDATE"
                    ),
                    {"customer": customer},
                )
                >= 1
            )
        calls.append(customer)
        raise BillingUnavailable()

    provider.create_portal = fail
    service = CheckoutService(
        transaction=lambda: role_session(db, "studio_worker"),
        web_transaction=client.app.state.web_transaction,
        gateway=provider,
        origin=str(client.base_url).rstrip("/"),
    )
    with db.begin() as connection:
        owner = connection.scalar(
            text("SELECT id FROM studio.users WHERE auth_user_id=:id"), {"id": auth_id}
        )
        assert owner != USER
        connection.execute(
            text(
                "INSERT INTO studio.billing_customers(user_id,provider_customer_id) "
                "VALUES(:owner,'cus_portal_failure'),(:other,'cus_portal_independent')"
            ),
            {"owner": owner, "other": USER},
        )
    try:
        for _ in range(3):
            with pytest.raises(BillingUnavailable):
                create_portal(service, Actor(owner))
        with pytest.raises(BillingRateLimited):
            create_portal(service, Actor(owner))
        with pytest.raises(BillingUnavailable):
            create_portal(service, Actor(USER))
        assert calls == ["cus_portal_failure"] * 3 + ["cus_portal_independent"]
        with db.begin() as connection:
            connection.execute(
                text(
                    "UPDATE studio.billing_customers SET portal_window=now()-interval '61 seconds' WHERE user_id=:id"
                ),
                {"id": owner},
            )
        with pytest.raises(BillingUnavailable):
            create_portal(service, Actor(owner))
        assert len(calls) == 5
    finally:
        with db.begin() as connection:
            connection.execute(
                text("DELETE FROM studio.billing_customers WHERE user_id IN (:owner,:other)"),
                {"owner": owner, "other": USER},
            )
