"""Server entry rules with real PostgreSQL/RLS, no browser state as authority."""

from contextlib import contextmanager

import pytest
from sqlalchemy.exc import OperationalError

from server.tests.integration.database.test_auth_storage import (  # noqa: F401
    database_engine,
    storage_db,
)
from server.tests.security.accounts import test_profile_preferences as support
from server.tests.security.accounts.test_onboarding_model import VALID

flow = support.flow
device = support.device


def complete(client):
    assert (
        client.patch(
            "/api/me/profile", json={"first_name": "Ivan", "last_name": "Koval"}
        ).status_code
        == 200
    )
    assert client.put("/api/me/onboarding", json=VALID).status_code == 200


def test_incomplete_repeat_login_cannot_bypass_dashboard(device):
    open_device, _, _ = device
    for client in [open_device(), open_device()]:
        result = client.get("/dashboard?lang=en", follow_redirects=False)
        assert result.status_code == 303
        assert result.headers["location"] == "/profile?lang=en"
        entry = client.get("/?lang=en", follow_redirects=False)
        assert entry.status_code == 303 and entry.headers["location"] == "/profile?lang=en"


def test_completed_new_device_skips_onboarding_and_enters_dashboard(device):
    open_device, _, _ = device
    complete(open_device())
    client = open_device()
    result = client.get("/onboarding?lang=en", follow_redirects=False)
    assert result.status_code == 303 and result.headers["location"] == "/dashboard?lang=en"
    result = client.get("/dashboard?lang=en")
    assert result.status_code == 200
    assert "Loading your schedule…" in result.text
    assert "data-next hidden" in result.text
    assert "data-occurrence=" not in result.text
    assert "data-start disabled" in result.text
    assert client.get("/api/me/plan").status_code == 402
    assert "data-start-workout" not in result.text
    assert "no-store" in result.headers["cache-control"]


@pytest.mark.parametrize("invalid", [False, True])
def test_dashboard_requires_valid_session(device, invalid):
    open_device, _, _ = device
    client = open_device()
    client.cookies.clear()
    if invalid:
        client.cookies.set("__Host-studio_session", "invalid")
    result = client.get("/dashboard?lang=uk", follow_redirects=False)
    assert result.status_code == 303
    assert result.headers["location"] == "/login?lang=uk"


def test_completion_db_failure_fails_closed(device):
    open_device, _, _ = device
    client = open_device()
    complete(client)

    @contextmanager
    def unavailable(actor):
        raise OperationalError("hidden", {}, Exception("offline"))
        yield

    client.app.state.web_transaction = unavailable
    assert client.get("/dashboard", follow_redirects=False).status_code == 503
    assert client.get("/progress", follow_redirects=False).status_code == 503
    for path in ["/", "/plans"]:
        result = client.get(path, follow_redirects=False)
        assert result.status_code == 200
        assert "data-member-shell" not in result.text
    assert client.get("/api/session").json()["setup_required"] is None


def test_missing_locale_survives_redirect_for_browser_display_preference(device):
    open_device, _, _ = device
    client = open_device()
    result = client.get("/dashboard", follow_redirects=False)
    assert result.headers["location"] == "/profile"


def test_google_default_callback_enters_guarded_dashboard(device):
    from urllib.parse import parse_qs, urlsplit

    open_device, _, _ = device
    client = open_device()
    response = client.post("/api/auth/oauth/google/start", json={})
    assert response.status_code == 200
    callback = parse_qs(urlsplit(response.json()["authorization_url"]).query)["redirect_to"][0]
    result = client.get(callback + "&code=synthetic-code", follow_redirects=False)
    assert result.status_code == 303 and result.headers["location"] == "/dashboard"
    result = client.get("/dashboard", follow_redirects=False)
    assert result.headers["location"] == "/profile"
    # A new login rotates the session; the previous CSRF token must not authorize writes.
    assert client.patch("/api/me/profile", json={"first_name": "Ivan"}).status_code == 403
    client.headers["X-CSRF-Token"] = client.get("/api/session").json()["csrf_token"]
    complete(client)
    assert client.get("/dashboard").status_code == 200


def test_completed_member_enters_cabinet_from_public_pages(device):
    open_device, _, _ = device
    client = open_device()
    complete(client)
    for path in ["/", "/plans"]:
        result = client.get(path + "?lang=en", follow_redirects=False)
        assert result.status_code == 303
        assert result.headers["location"] == "/dashboard?lang=en"
    result = client.get("/progress?lang=en")
    assert result.status_code == 200
    assert "data-member-shell" in result.text
    assert "No results yet" in result.text
    assert 'href="/?lang=en#directions"' not in result.text


def test_progress_uses_same_completion_gate(device):
    open_device, _, _ = device
    client = open_device()
    assert (
        client.get("/progress?lang=en", follow_redirects=False).headers["location"]
        == "/profile?lang=en"
    )
    client.cookies.clear()
    assert (
        client.get("/progress?lang=en", follow_redirects=False).headers["location"]
        == "/login?lang=en"
    )
    assert client.get("/?lang=en", follow_redirects=False).status_code == 200
