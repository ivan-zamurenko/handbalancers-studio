"""Private bilingual exercise editor API."""

from collections.abc import Callable
from typing import Annotated, Concatenate
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse
from studio.accounts.service import WebTransaction
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.catalog import publishing, service
from studio.db import UnsafeWebRole
from studio.shared.context import Actor

router = APIRouter(prefix="/api/coach/exercises")


async def _call[**P](
    request: Request,
    operation: Callable[Concatenate[WebTransaction, Actor, P], dict],
    *args: P.args,
    **kwargs: P.kwargs,
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=request.method != "GET")
    try:
        draft = await run_db(operation, transaction, actor, *args, **kwargs)
    except service.StaleDraft:
        raise HTTPException(409) from None
    except (service.UnknownCategory, publishing.IncompleteDraft):
        raise HTTPException(422) from None
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(
        jsonable_encoder(draft),
        status_code=201 if request.method == "POST" else 200,
        headers=HEADERS,
    )


@router.post("", status_code=201)
async def create(request: Request, body: service.CreateDraft) -> JSONResponse:
    return await _call(request, service.create_draft, body)


@router.get("/{id}")
async def get(request: Request, id: UUID) -> JSONResponse:
    return await _call(request, service.get_draft, id)


@router.patch("/{id}")
async def patch(request: Request, id: UUID, body: service.PatchDraft) -> JSONResponse:
    return await _call(request, service.patch_draft, id, body)


@router.post("/{id}/publish", status_code=201)
async def publish(
    request: Request,
    id: UUID,
    body: publishing.PublishDraft,
    key: Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")],
) -> JSONResponse:
    if len(request.headers.getlist("Idempotency-Key")) != 1:
        raise HTTPException(422)
    return await _call(request, publishing.publish, id, body, key)
