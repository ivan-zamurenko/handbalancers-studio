"""Exercise resource budgets at the ASGI boundary without a network or database."""

import asyncio
import json
from threading import Event

import pytest
from pydantic import ValidationError
from studio.accounts import routes
from studio.auth.db_work import run_db
from studio.main import create_app
from studio.shared import security


def scope(path="/resource-probe", method="POST"):
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }


def application():
    app = create_app({"app_env": "test"})

    async def probe(body: dict):
        if body.get("raise"):
            raise RuntimeError("synthetic-private-exception")
        return {"ok": True}

    app.add_api_route("/resource-probe", probe, methods=["POST"])
    return app


async def invoke(app, receive, path="/resource-probe", method="POST"):
    messages = []

    async def send(message):
        messages.append(message)

    await app(scope(path, method), receive, send)
    assert sum(m["type"] == "http.response.start" for m in messages) == 1
    return messages


async def empty_body():
    return {"type": "http.request", "body": b"{}", "more_body": False}


def test_thousand_slow_bodies_have_no_admission_queue():
    async def scenario():
        app = application()
        entered = 0
        ready = [asyncio.Event() for _ in range(1000)]
        hold = asyncio.Event()
        results = [[] for _ in ready]

        async def request(index):
            async def receive():
                nonlocal entered
                entered += 1
                ready[index].set()
                await hold.wait()
                return await empty_body()

            async def send(message):
                results[index].append(message)
                if message["type"] == "http.response.start":
                    ready[index].set()

            await app(scope(), receive, send)

        tasks = [asyncio.create_task(request(i)) for i in range(1000)]
        try:
            await asyncio.wait_for(asyncio.gather(*(event.wait() for event in ready)), 3)
            assert entered == 64
            rejected = [messages for messages in results if messages]
            assert len(rejected) == 936
            for messages in rejected:
                assert messages[0]["status"] == 503
                headers = dict(messages[0]["headers"])
                assert headers[b"retry-after"] == b"1"
                assert headers[b"cache-control"] == b"no-store"
                assert headers[b"x-content-type-options"] == b"nosniff"
                payload = json.loads(messages[-1]["body"])
                assert payload["error"]["request_id"] == headers[b"x-request-id"].decode()
            health = await invoke(app, empty_body, "/health/live", "GET")
            assert health[0]["status"] == 200
            assert (await invoke(app, empty_body, "/health/live"))[0]["status"] == 503
            hold.set()
            await asyncio.gather(*tasks)
            assert (await invoke(app, empty_body))[0]["status"] == 200
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(scenario())


@pytest.mark.parametrize("drip", ["missing", "slow", "empty"])
def test_entire_body_has_one_deadline(monkeypatch, drip):
    monkeypatch.setattr(security, "BODY_READ_SECONDS", 0.04, raising=False)
    monkeypatch.setattr(security, "MAX_IN_FLIGHT", 1, raising=False)

    async def scenario():
        first = True

        async def receive():
            nonlocal first
            if drip == "missing":
                await asyncio.Event().wait()
            if drip == "empty":
                return {"type": "http.request", "body": b"", "more_body": True}
            await asyncio.sleep(0.01)
            body = b'{"value":"' if first else b"a"
            first = False
            return {"type": "http.request", "body": body, "more_body": True}

        app = application()
        messages = await asyncio.wait_for(invoke(app, receive), 0.5)
        assert messages[0]["status"] == 408
        assert json.loads(messages[-1]["body"])["error"]["code"] == "request_timeout"
        assert dict(messages[0]["headers"])[b"cache-control"] == b"no-store"
        assert (await invoke(app, empty_body))[0]["status"] == 200

    asyncio.run(scenario())


@pytest.mark.parametrize("outcome", ["cancel", "disconnect", "exception", "success"])
def test_admission_slot_is_reusable_after_every_exit(monkeypatch, outcome):
    monkeypatch.setattr(security, "MAX_IN_FLIGHT", 1, raising=False)

    async def scenario():
        app = application()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def receive():
            entered.set()
            await release.wait()
            if outcome == "disconnect":
                return {"type": "http.disconnect"}
            body = b'{"raise":true}' if outcome == "exception" else b"{}"
            return {"type": "http.request", "body": body, "more_body": False}

        task = asyncio.create_task(invoke(app, receive))
        try:
            await asyncio.wait_for(entered.wait(), 1)
            assert (await invoke(app, empty_body))[0]["status"] == 503
            if outcome == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                release.set()
                messages = await task
                assert (
                    messages[0]["status"]
                    == {"disconnect": 400, "exception": 500, "success": 200}[outcome]
                )
                assert b"synthetic-private-exception" not in messages[-1]["body"]
            assert (await invoke(app, empty_body))[0]["status"] == 200
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


def test_timezone_validation_does_not_repeat_filesystem_enumeration(monkeypatch):
    original = routes.available_timezones
    calls = 0

    def counted():
        nonlocal calls
        calls += 1
        return original()

    cached = getattr(routes, "_timezones", None)
    if cached:
        cached.cache_clear()
    monkeypatch.setattr(routes, "available_timezones", counted)
    try:
        for _ in range(30):
            assert routes.ProfilePatch(timezone="UTC").timezone == "UTC"
            with pytest.raises(ValidationError):
                routes.ProfilePatch(timezone="not/a/timezone")
        assert calls == 1
    finally:
        if cached:
            cached.cache_clear()


def test_cancelled_request_keeps_slot_until_worker_finishes(monkeypatch):
    monkeypatch.setattr(security, "MAX_IN_FLIGHT", 1)

    async def scenario():
        app = application()
        entered = asyncio.Event()
        release = Event()
        loop = asyncio.get_running_loop()

        def blocking_work():
            loop.call_soon_threadsafe(entered.set)
            release.wait(timeout=3)

        async def handler():
            await run_db(blocking_work)
            return {"ok": True}

        app.add_api_route("/blocking-work", handler, methods=["GET"])
        task = asyncio.create_task(invoke(app, empty_body, "/blocking-work", "GET"))
        try:
            await asyncio.wait_for(entered.wait(), 1)
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
            assert (await invoke(app, empty_body))[0]["status"] == 503
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 1)
            assert (await invoke(app, empty_body))[0]["status"] == 200
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
