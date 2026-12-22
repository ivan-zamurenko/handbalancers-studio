"""Member planning reads use the session owner, never a caller-supplied identity."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole
from studio.planning import queries

router = APIRouter(prefix="/api/me")


@router.get("/plan")
async def plan(request: Request) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    try:
        result = await run_db(queries.overview, transaction, actor)
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(jsonable_encoder(result), headers=HEADERS)


@router.get("/calendar")
async def calendar(
    request: Request,
    first: Annotated[str, Query(alias="from", pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")],
    last: Annotated[str, Query(alias="to", pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")],
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    try:
        result = await run_db(
            queries.calendar,
            transaction,
            actor,
            date.fromisoformat(first),
            date.fromisoformat(last),
        )
    except ValueError:
        raise HTTPException(422) from None
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(jsonable_encoder(result), headers=HEADERS)
