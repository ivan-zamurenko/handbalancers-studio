"""Only the explicit roster and its limited client projection are public routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from studio.accounts import coach_access
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole

router = APIRouter(prefix="/api/coach/clients")


@router.get("")
async def clients(
    request: Request, after: UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    try:
        page = await run_db(coach_access.roster, transaction, actor, after=after, limit=limit)
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(jsonable_encoder(page), headers=HEADERS)


@router.get("/{id}")
async def client_detail(request: Request, id: UUID) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    try:
        member = await run_db(coach_access.client_detail, transaction, actor, id)
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(jsonable_encoder(member), headers=HEADERS)
