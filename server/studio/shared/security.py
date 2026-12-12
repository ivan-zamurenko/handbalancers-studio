"""Bound request admission and parsing, retaining the public error envelope."""

import asyncio

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from studio.shared.errors import error_response

MAX_BODY_BYTES = 64 * 1024
BODY_READ_SECONDS = 10.0
MAX_IN_FLIGHT = 64
SECURITY_HEADERS = {
    b"x-content-type-options": b"nosniff",
    b"referrer-policy": b"no-referrer",
    b"content-security-policy": (
        b"default-src 'self'; script-src 'self'; style-src 'self'; "
        b"img-src 'self' data:; connect-src 'self'; object-src 'none'; "
        b"base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    ),
}


class RequestAdmissionMiddleware:
    """Per-process, fail-fast admission; never queue unlimited request tasks.

    The check/increment has no await on the ASGI event loop. Release only after
    the downstream app settles, including its cancellation-safe DB work.
    Socket/header limits remain the responsibility of the edge/ASGI server.
    """

    def __init__(self, app: ASGIApp):
        self.app = app
        self.active = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (
            scope["method"] in {"GET", "HEAD"} and scope["path"] == "/health/live"
        ):
            await self.app(scope, receive, send)
            return
        if self.active >= MAX_IN_FLIGHT:
            await error_response(503, scope["state"]["request_id"], headers={"Retry-After": "1"})(
                scope, receive, send
            )
            return
        self.active += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.active -= 1


class RequestBodyLimitMiddleware:
    """Count actual chunks; Content-Length is only an early rejection hint.

    Kept local so both early and streamed failures use our JSON error contract.
    No buffering, request body logging or draining of an oversized upload.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                if not value.isdigit() or len(value) > 20:
                    await error_response(400, scope["state"]["request_id"])(scope, receive, send)
                    return
                if int(value) > MAX_BODY_BYTES:
                    await error_response(413, scope["state"]["request_id"])(scope, receive, send)
                    return
        size = 0
        deadline = asyncio.get_running_loop().time() + BODY_READ_SECONDS

        async def bounded_receive() -> Message:
            nonlocal size
            # One deadline for the entire body, including a stream of tiny chunks.
            # Do not impose a cancellation deadline on a running transaction.
            if asyncio.get_running_loop().time() >= deadline:
                raise HTTPException(408)
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                raise HTTPException(408) from None
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > MAX_BODY_BYTES:
                    # FastAPI/Starlette's inner exception handler serializes this.
                    raise HTTPException(413)
            return message

        await self.app(scope, bounded_receive, send)
