"""Both the link and protected destination use the live profile role."""

from fastapi.testclient import TestClient
from studio.main import create_app

from server.tests.integration.onboarding import test_coach_access as links

database_engine = links.database_engine
storage_db = links.storage_db
flow = links.flow
device = links.device
coach = links.coach
PATH = "/coach/assignments/new"


def test_coach_entry(coach):
    client = coach[0]
    page = client.get(PATH)
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    assert "data-assignment" in page.text
    assert PATH in client.get("/programs").text
    assert PATH not in client.get("/openapi.json").json()["paths"]


def test_member_cannot_open(device):
    client = device[0]()
    assert PATH not in client.get("/programs").text
    assert client.get(PATH).status_code == 403
    guest = TestClient(create_app({"app_env": "test"}))
    assert guest.get(PATH).status_code == 401
