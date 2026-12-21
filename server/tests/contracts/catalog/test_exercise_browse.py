"""Public contract without a database. Real paid access and search run in test_browse_access."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from studio.main import create_app

ROOT = "/api/catalog/exercises"


@pytest.fixture
def client():
    with TestClient(create_app({"app_env": "test"})) as api:
        yield api


def test_member_sees_published_only(client):
    for path in (ROOT, f"{ROOT}/{uuid4()}/versions/1"):
        response = client.get(path, params={"role": "coach", "plan": "pro"})
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"


def test_search_pagination_stable(client):
    for params in ({"limit": 0}, {"limit": 51}, {"cursor": "garbage"}, {"query": "a" * 121}):
        assert client.get(ROOT, params=params).status_code == 422


def test_query_is_parameterized(client):
    from studio.catalog.queries import browse_statement

    needle = "' OR true --_%"
    stmt = browse_statement(query=needle, category="balance", locale="uk", cursor=None, limit=20)
    compiled = stmt.compile()
    assert needle not in str(compiled)
    assert needle in compiled.params.values()


def test_localized_instruction(client):
    target = f"{ROOT}/{uuid4()}/versions/"
    assert client.get(target + "1", params={"locale": "de"}).status_code == 422
    assert client.get(target + "0").status_code == 422
    assert client.get(target + "1", params={"locale": "en"}).status_code == 401


def test_reset_empty_filters_is_not_a_validation_error(client):
    assert client.get(ROOT + "?query=&category=&cursor=").status_code == 401
    assert client.get(ROOT + "?category=bad%20value").status_code == 422
