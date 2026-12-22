"""Access checks receive only references, no content or remote links."""

from uuid import uuid4

import pytest
from studio.shared.context import Actor

USER = Actor(uuid4())


def approved(actor, version_id):
    return actor == USER


class Synthetic:
    def __init__(self):
        self.inspected = []

    def inspect(self, *, owner_id, version_id):
        self.inspected.append((owner_id, version_id))
        return "ai_accessible"


def test_view_not_analysis():
    from importlib.util import find_spec

    assert find_spec("studio.media.access") is not None, "Media access policy absent"
    from studio.media.access import Evidence, decide

    ref = Evidence(USER.user_id, uuid4(), "youtube")
    assert decide(USER, ref) == "human_viewable"
    assert decide(USER, ref, check_permission=approved) == "human_viewable"


@pytest.mark.parametrize(
    "provider",
    [
        "https://example.test/redirect",
        "http://127.0.0.1/",
        "file:///tmp/file",
        "//localhost",
        "data:video/x",
        "unknown",
    ],
)
def test_no_arbitrary_download(provider, monkeypatch):
    import socket

    from studio.media.access import Evidence, decide

    def forbidden(*args, **kwargs):
        pytest.fail("No network calls from access decisions")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    adapter = Synthetic()
    assert (
        decide(
            USER,
            Evidence(USER.user_id, uuid4(), provider),
            check_permission=approved,
            adapters={provider: adapter},
        )
        == "unsupported"
    )
    assert adapter.inspected == []


@pytest.mark.parametrize("provider", ["vimeo", "drive", "upload"])
def test_provider_disabled_closed(provider):
    from studio.media.access import Evidence, decide

    assert (
        decide(USER, Evidence(USER.user_id, uuid4(), provider), check_permission=approved)
        == "unsupported"
    )


def test_no_publicity_change():
    from studio.media.access import Evidence, decide

    adapter = Synthetic()
    ref = Evidence(USER.user_id, uuid4(), "upload")
    registry = {"upload": adapter}
    assert decide(USER, ref, adapters=registry) == "needs_permission"
    assert (
        decide(Actor(uuid4()), ref, adapters=registry, check_permission=approved) == "unsupported"
    )
    assert (
        decide(
            USER,
            Evidence(USER.user_id, uuid4(), "upload", revoked=True),
            adapters=registry,
            check_permission=approved,
        )
        == "unsupported"
    )
    assert (
        decide(USER, ref, adapters=registry, check_permission=lambda actor, version_id: False)
        == "needs_permission"
    )
    assert adapter.inspected == []
    assert decide(USER, ref, adapters=registry, check_permission=approved) == "ai_accessible"
    assert adapter.inspected == [(USER.user_id, ref.version_id)]
    assert not hasattr(ref, "url") and not hasattr(ref, "public")


def test_unknown_status_fails_closed():
    from studio.media.access import Evidence, decide

    class Invalid:
        def inspect(self, **kwargs):
            return "accessible"

    assert (
        decide(
            USER,
            Evidence(USER.user_id, uuid4(), "upload"),
            adapters={"upload": Invalid()},
            check_permission=approved,
        )
        == "unsupported"
    )
