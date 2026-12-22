"""Private endpoints enforce authentication with no public data fallback."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from studio.main import create_app


@pytest.mark.parametrize(
    "path",
    [
        "/api/catalog/programs",
        "/api/me/programs",
        f"/api/program-versions/{uuid4()}/tree",
        "/programs",
        "/programs/new",
        f"/programs/{uuid4()}/edit",
    ],
)
def test_authorized_read_only(path):
    client = TestClient(create_app({"app_env": "test"}))
    result = client.get(path)
    assert result.status_code in {401, 503}
    assert result.headers["cache-control"] == "no-store"
    assert "items" not in result.text
