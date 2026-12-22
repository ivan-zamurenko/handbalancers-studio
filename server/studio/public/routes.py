"""Read-only public pages, rendered from approved copy with explicit locale."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates
from starlette.responses import HTMLResponse, RedirectResponse

from studio.accounts.entry import entry_destination
from studio.auth.dependencies import verified_profile
from studio.public.levels import LEVELS
from studio.shared.i18n import get_locale

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[2] / "templates")
# Presentation prices in EUR minor units; never an entitlement or checkout source.
PLANS = (
    (
        "essential",
        "Essential",
        1999,
        "Ви обираєте програму й тренуєтеся самостійно.",
        "Pick a programme and train on your own.",
        ("Усі програми студії", "Конструктор власних занять", "Журнал підходів і прогресу"),
        ("All studio programmes", "Build your own workouts", "Track sets and progress"),
    ),
    (
        "plus",
        "Plus",
        4999,
        "ШІ пропонує, що змінити в наступному тренуванні.",
        "AI suggests what to change in your next session.",
        (
            "Усе з Essential",
            "AI-розбір за відео й журналом",
            "Оновлення плану на тиждень",
            "Без щотижневої перевірки тренером",
        ),
        (
            "Everything in Essential",
            "AI feedback on your clips and log",
            "Updates to your weekly plan",
            "No weekly coach review",
        ),
    ),
    (
        "pro",
        "Pro",
        17999,
        "Іван щотижня розбирає вашу техніку та коригує план.",
        "Ivan reviews your technique and adjusts your plan every week.",
        (
            "Усе з Plus",
            "Особиста щотижнева перевірка відео",
            "Коментарі Івана до вправ",
            "Зміни в програмі затверджує Іван",
        ),
        (
            "Everything in Plus",
            "Personal weekly video review",
            "Ivan’s feedback on your exercises",
            "Ivan approves plan changes",
        ),
    ),
    (
        "pro-plus",
        "Pro+",
        29999,
        "Ви працюєте з Іваном особисто й обговорюєте техніку наживо.",
        "Work directly with Ivan and discuss your technique live.",
        (
            "Усе з Pro",
            "Два дзвінки по 30 хв за платіжний період",
            "Особистий чат у погоджених межах",
        ),
        (
            "Everything in Pro",
            "Two 30-minute calls per billing period",
            "Private chat within agreed limits",
        ),
    ),
)


def render(request: Request, template: str, *, signed_in: bool = False) -> HTMLResponse:
    language = get_locale(request.query_params.get("lang"))

    translations: list[tuple[str, str]] = [
        ("Завантажуємо сторінку…", "Loading page…"),
        ("Завантажуємо…", "Loading…"),
    ]

    def copy(uk: str, en: str) -> str:
        pair = (uk, en)
        if pair not in translations:
            translations.append(pair)
        return uk if language == "uk" else en

    oauth = getattr(request.app.state, "oauth_service", None)
    providers: frozenset[str] = getattr(oauth, "providers", frozenset())
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={
            "language": language,
            "copy": copy,
            "translations": translations,
            "plans": PLANS,
            "levels": LEVELS,
            "billing_available": getattr(request.app.state, "checkout_service", None) is not None,
            "page_path": request.url.path,
            "oauth_providers": providers,
            "email_auth_enabled": request.app.state.settings.auth_email_enabled,
            "oauth_feedback": request.query_params.get("oauth", ""),
            "signed_in": signed_in,
        },
        headers={
            "Cache-Control": "no-store",
        },
    )


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index(request: Request):
    destination = await public_entry_destination(request)
    if destination != "/login":
        return member_redirect(request, destination)
    return render(request, "public/index.html")


@router.get("/plans", response_class=HTMLResponse, include_in_schema=False)
async def plans_page(request: Request):
    destination = await public_entry_destination(request)
    if destination != "/login":
        return member_redirect(request, destination)
    return render(request, "public/plans.html")


async def public_entry_destination(request: Request) -> str:
    # Public copy stays available during auth outages. This fallback grants no
    # member access: dashboard/progress still use the fail-closed entry guard.
    try:
        return await entry_destination(request)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return "/login"


@router.get("/onboarding", response_class=HTMLResponse, include_in_schema=False)
async def onboarding_page(request: Request):
    destination = await entry_destination(request)
    if destination != "/login":
        return member_redirect(request, destination)
    return render(request, "public/onboarding.html")


async def auth_page(request: Request, template: str) -> HTMLResponse:
    # Keep recovery available during an outage. Only a verified session can
    # produce a signed-in header. Public entry routes redirect signed-in users.
    try:
        await verified_profile(request)
    except HTTPException as error:
        if error.status_code not in (401, 503):
            raise
        return render(request, template)
    return render(request, template, signed_in=True)


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page(request: Request) -> HTMLResponse:
    return await auth_page(request, "auth/login.html")


@router.get("/recovery", response_class=HTMLResponse, include_in_schema=False)
async def recovery_page(request: Request) -> HTMLResponse:
    return await auth_page(request, "auth/recovery.html")


@router.get("/register", response_class=HTMLResponse, include_in_schema=False)
async def register_page(request: Request) -> HTMLResponse:
    return await auth_page(request, "auth/register.html")


@router.get("/profile", response_class=HTMLResponse, include_in_schema=False)
async def profile_page(request: Request) -> HTMLResponse:
    return render(request, "member/profile.html")


@router.get("/verify-email", response_class=HTMLResponse, include_in_schema=False)
async def verify_page(request: Request) -> HTMLResponse:
    return await auth_page(request, "auth/verify.html")


def member_redirect(request: Request, destination: str) -> RedirectResponse:
    suffix = (
        f"?lang={get_locale(request.query_params['lang'])}"
        if "lang" in request.query_params
        else ""
    )
    return RedirectResponse(
        f"{destination}{suffix}", status_code=303, headers={"Cache-Control": "no-store"}
    )


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def dashboard_page(request: Request):
    destination = await entry_destination(request)
    if destination != "/dashboard":
        return member_redirect(request, destination)
    return render(request, "member/dashboard.html")


@router.get("/progress", response_class=HTMLResponse, include_in_schema=False)
async def progress_page(request: Request):
    destination = await entry_destination(request)
    if destination != "/dashboard":
        return member_redirect(request, destination)
    return render(request, "member/progress.html")
