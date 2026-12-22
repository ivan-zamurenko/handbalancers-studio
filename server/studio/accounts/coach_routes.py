"""Authenticated roster and explicit coaching commands."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from studio.accounts import coach_access
from studio.accounts.service import RevisionConflict
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole
from studio.planning import assignments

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


@router.post("/{id}/assignments", status_code=201)
async def assign_primary(
    request: Request, id: UUID, body: assignments.AssignPrimary
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=True)
    settings = request.app.state.settings
    ready = frozenset(
        capability
        for capability, enabled in (
            ("training_write", settings.training_write_ready),
            ("weekly_human_review", settings.weekly_human_review_ready),
        )
        if enabled
    )
    try:
        result = await run_db(assignments.assign_primary, transaction, actor, id, body, ready=ready)
    except RevisionConflict as conflict:
        return JSONResponse({"current": conflict.current}, status_code=409, headers=HEADERS)
    except assignments.InvalidStart:
        raise HTTPException(422) from None
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(result, headers=HEADERS, status_code=201)
