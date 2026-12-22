"""Authenticated training commands always use the current session owner."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.db import UnsafeWebRole
from studio.shared.errors import error_response
from studio.training import start

router = APIRouter(prefix="/api/scheduled-workouts")


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_revision: int = Field(ge=1, le=2147483647)


@router.post("/{id}/start", status_code=201)
async def begin_workout(
    request: Request,
    id: UUID,
    body: StartRequest,
    idempotency_key: Annotated[str, Header(pattern=r"^[!-~]{1,128}$")],
) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=True)
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise HTTPException(422)
    try:
        result = await run_db(
            start.start,
            transaction,
            actor,
            id,
            body.expected_revision,
            idempotency_key,
            enabled=request.app.state.settings.training_write_ready,
        )
    except start.ActiveSession:
        return error_response(409, request.state.request_id, code="active_session_exists")
    except start.StartConflict:
        raise HTTPException(409) from None
    except (SQLAlchemyError, UnsafeWebRole):
        raise HTTPException(503) from None
    return JSONResponse(jsonable_encoder(result), status_code=201, headers=HEADERS)
