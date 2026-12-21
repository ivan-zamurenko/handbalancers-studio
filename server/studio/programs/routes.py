"""Private draft endpoints for authenticated program authors."""

from collections.abc import Callable
from typing import Concatenate
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse
from studio.accounts.service import WebTransaction
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole
from studio.programs import service
from studio.shared.context import Actor

router = APIRouter(prefix="/api/programs")


async def _call[**P](
    request: Request,
    operation: Callable[Concatenate[WebTransaction, Actor, P], dict],
    *args: P.args,
    **kwargs: P.kwargs,
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=request.method != "GET")
    try:
        draft = await run_db(operation, transaction, actor, *args, **kwargs)
    except service.StaleProgram:
        raise HTTPException(409) from None
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(
        jsonable_encoder(draft),
        headers=HEADERS,
        status_code=201 if request.method == "POST" else 200,
    )


@router.post("", status_code=201)
async def create(request: Request, body: service.CreateProgram) -> JSONResponse:
    return await _call(request, service.create, body)


@router.get("/{id}")
async def get(request: Request, id: UUID) -> JSONResponse:
    return await _call(request, service.get, id)


@router.patch("/{id}")
async def rename(request: Request, id: UUID, body: service.RenameProgram) -> JSONResponse:
    return await _call(request, service.rename, id, body)
