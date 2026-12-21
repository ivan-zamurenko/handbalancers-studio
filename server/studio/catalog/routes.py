"""Private bilingual exercise editor API."""

from collections.abc import Callable
from typing import Annotated, Concatenate, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import HTMLResponse, JSONResponse
from studio.accounts.service import WebTransaction
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.catalog import publishing, queries, service
from studio.db import UnsafeWebRole
from studio.public.routes import render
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
async def create(
    request: Request,
    body: service.CreateDraft,
    key: Annotated[str | None, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")] = None,
) -> JSONResponse:
    if len(request.headers.getlist("Idempotency-Key")) > 1:
        raise HTTPException(422)
    return await _call(request, service.create_draft, body, key)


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


published_router = APIRouter(prefix="/api/catalog/exercises")


@published_router.get("")
async def list_exercises(
    request: Request,
    query: Annotated[str, Query(max_length=120, pattern=r"^[^\x00]*$")] = "",
    category: Annotated[str | None, Query(pattern=r"^(?:[a-z][a-z0-9_-]{0,63})?$")] = None,
    locale: Literal["uk", "en"] = "uk",
    cursor: UUID | Literal[""] | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> JSONResponse:
    return await _call(
        request,
        queries.browse,
        query=query,
        category=category or None,
        locale=locale,
        cursor=cursor or None,
        limit=limit,
    )


@published_router.get("/{id}/versions/{version}")
async def view_version(
    request: Request,
    id: UUID,
    version: Annotated[int, Path(ge=1, le=2147483647)],
    locale: Literal["uk", "en"] = "uk",
) -> JSONResponse:
    return await _call(request, queries.detail, id, version, locale)


editor_router = APIRouter(prefix="/coach/exercises", include_in_schema=False)


async def _editor(request: Request, exercise_id: UUID | None) -> HTMLResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    try:
        await run_db(service.authorize_editor, transaction, actor, exercise_id)
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return render(request, "coach/exercise_editor.html", signed_in=True)


@editor_router.get("")
async def new_editor(request: Request) -> HTMLResponse:
    return await _editor(request, None)


@editor_router.get("/{id}/edit")
async def edit_page(request: Request, id: UUID) -> HTMLResponse:
    return await _editor(request, id)
