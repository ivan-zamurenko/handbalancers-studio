"""Thin HTTP for own profile/preferences; identity only from the session cookie."""

from functools import cache
from typing import Annotated, Literal
from zoneinfo import available_timezones

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from starlette.responses import JSONResponse

from studio.accounts import onboarding, service
from studio.auth.db_work import run_db
from studio.auth.dependencies import authenticated_actor
from studio.auth.oauth_routes import HEADERS
from studio.auth.schemas import Name

router = APIRouter(prefix="/api/me")


@cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _timezone(value: str) -> str:
    if value not in _timezones():
        raise ValueError("Unknown timezone")
    return value


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    first_name: Name | None = None
    last_name: Name | None = None
    locale: Literal["uk", "en"] | None = None
    timezone: Annotated[str, AfterValidator(_timezone)] | None = None


class PreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    theme_preference: Literal["auto", "light", "dark"]
    expected_revision: int = Field(ge=0, le=2_147_483_647)


@router.get("/profile")
async def read_profile(request: Request) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    return JSONResponse(await run_db(service.get_profile, transaction, actor), headers=HEADERS)


@router.patch("/profile")
async def patch_profile(request: Request, data: ProfilePatch) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=True)
    changes = data.model_dump(exclude_none=True)
    profile = await run_db(service.update_profile, transaction, actor, changes)
    return JSONResponse(profile, headers=HEADERS)


@router.get("/preferences")
async def read_preferences(request: Request) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    current = await run_db(service.get_preferences, transaction, actor)
    return JSONResponse(current, headers=HEADERS)


@router.patch("/preferences")
async def patch_preferences(request: Request, data: PreferencesPatch) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=True)
    try:
        current = await run_db(
            service.update_preferences,
            transaction,
            actor,
            data.theme_preference,
            data.expected_revision,
        )
    except service.RevisionConflict as conflict:
        return JSONResponse({"current": conflict.current}, status_code=409, headers=HEADERS)
    return JSONResponse(current, headers=HEADERS)


@router.get("/onboarding")
async def read_onboarding(request: Request) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=False)
    current = await run_db(onboarding.get_onboarding, transaction, actor)
    return JSONResponse(current, headers=HEADERS)


@router.put("/onboarding")
async def put_onboarding(request: Request, data: onboarding.OnboardingInput) -> JSONResponse:
    actor, transaction = await authenticated_actor(request, mutating=True)
    try:
        current = await run_db(onboarding.save_onboarding, transaction, actor, data)
    except service.RevisionConflict as conflict:
        return JSONResponse({"current": conflict.current}, status_code=409, headers=HEADERS)
    return JSONResponse(current, headers=HEADERS)
