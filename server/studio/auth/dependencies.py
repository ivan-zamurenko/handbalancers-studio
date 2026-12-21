"""Authenticate the request before opening the product transaction."""

from uuid import UUID

from fastapi import HTTPException, Request

from studio.accounts.service import WebTransaction
from studio.auth.csrf import require_csrf, same_origin
from studio.auth.jwt import InvalidIdentity
from studio.auth.oauth_routes import service_for, session_name
from studio.auth.refresh import RefreshUnavailable
from studio.auth.token_store import StoreError
from studio.shared.context import Actor


async def verified_profile(request: Request) -> dict[str, object]:
    cookie = request.cookies.get(session_name(request))
    if not cookie:
        raise HTTPException(401)
    try:
        return await service_for(request).session_profile(cookie)
    except (StoreError, InvalidIdentity):
        raise HTTPException(401) from None
    except RefreshUnavailable:
        raise HTTPException(503, headers={"Retry-After": "5"}) from None


async def authenticated_actor(request: Request, *, mutating: bool) -> tuple[Actor, WebTransaction]:
    if mutating:
        same_origin(request)
    profile = await verified_profile(request)
    if mutating:
        cookie = request.cookies[session_name(request)]
        require_csrf(request, service_for(request).csrf_token(cookie))
    transaction = getattr(request.app.state, "web_transaction", None)
    if transaction is None:
        raise HTTPException(503)
    return Actor(UUID(str(profile["id"]))), transaction
