"""Private draft endpoints for authenticated program authors."""

from collections.abc import Callable
from typing import Annotated, Concatenate
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import HTMLResponse, JSONResponse
from studio.accounts.service import WebTransaction
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor, verified_profile
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole
from studio.programs import (
    blocks,
    cloning,
    prescriptions,
    publishing,
    queries,
    service,
    targets,
    workouts,
)
from studio.public.routes import render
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
    except service.InvalidStructure:
        raise HTTPException(422) from None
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


version_router = APIRouter(prefix="/api/program-versions")


@version_router.post("/{id}/clone", status_code=201)
async def clone(request: Request, id: UUID, body: cloning.Clone) -> JSONResponse:
    return await _call(request, cloning.clone, id, body)


@version_router.post("/{id}/publish", status_code=201)
async def publish(
    request: Request,
    id: UUID,
    body: publishing.PublishDraft,
    key: Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")],
) -> JSONResponse:
    if len(request.headers.getlist("Idempotency-Key")) != 1:
        raise HTTPException(422)
    return await _call(request, publishing.publish, id, body, key)


@version_router.post("/{id}/workouts", status_code=201)
async def add_workout(request: Request, id: UUID, body: workouts.CreateWorkout) -> JSONResponse:
    return await _call(request, workouts.append, id, body)


@version_router.put("/{id}/workout-order")
async def reorder(request: Request, id: UUID, body: workouts.Reorder) -> JSONResponse:
    return await _call(request, workouts.reorder, id, body)


tree_router = APIRouter(prefix="/api")


@tree_router.post("/program-workouts/{id}/blocks", status_code=201)
async def add_block(request: Request, id: UUID, body: blocks.CreateBlock) -> JSONResponse:
    return await _call(request, blocks.append, id, body)


@tree_router.patch("/workout-blocks/{id}")
async def edit_block(request: Request, id: UUID, body: blocks.PatchBlock) -> JSONResponse:
    return await _call(request, blocks.patch, id, body)


@tree_router.post("/workout-blocks/{id}/exercises", status_code=201)
async def add_exercise(
    request: Request, id: UUID, body: prescriptions.CreatePrescription
) -> JSONResponse:
    return await _call(request, prescriptions.append, id, body)


@tree_router.patch("/program-exercises/{id}")
async def edit_exercise(
    request: Request, id: UUID, body: prescriptions.PatchPrescription
) -> JSONResponse:
    return await _call(request, prescriptions.patch, id, body)


@tree_router.put("/program-exercises/{id}/targets")
async def replace_targets(request: Request, id: UUID, body: targets.SetTargets) -> JSONResponse:
    return await _call(request, targets.replace, id, body)


@tree_router.get("/catalog/programs")
async def catalog(
    request: Request,
    query: Annotated[str, Query(max_length=240, pattern=r"^[^\x00]*$")] = "",
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
) -> JSONResponse:
    return await _call(request, queries.browse, mine=False, query=query, cursor=cursor, limit=limit)


@tree_router.get("/me/programs")
async def mine(
    request: Request,
    query: Annotated[str, Query(max_length=240, pattern=r"^[^\x00]*$")] = "",
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
) -> JSONResponse:
    return await _call(request, queries.browse, mine=True, query=query, cursor=cursor, limit=limit)


@version_router.get("/{id}/tree")
async def tree(request: Request, id: UUID) -> JSONResponse:
    return await _call(request, queries.tree, id)


page_router = APIRouter(include_in_schema=False)


@page_router.get("/programs")
async def programs_page(request: Request) -> HTMLResponse:
    profile = await verified_profile(request)
    if getattr(request.app.state, "web_transaction", None) is None:
        raise HTTPException(503)
    request.state.show_assignments = profile.get("role") == "coach"
    return render(request, "member/programs.html", signed_in=True)


@page_router.get("/coach/assignments/new")
async def assignment_page(request: Request) -> HTMLResponse:
    profile = await verified_profile(request)
    if profile.get("role") != "coach":
        raise HTTPException(403)
    if getattr(request.app.state, "web_transaction", None) is None:
        raise HTTPException(503)
    return render(request, "coach/assignment.html", signed_in=True)


@page_router.get("/programs/new")
@page_router.get("/programs/{id:uuid}/edit")
async def program_builder_page(request: Request) -> HTMLResponse:
    await authenticated_actor(request, mutating=False)
    return render(request, "shared/program_builder.html", signed_in=True)
