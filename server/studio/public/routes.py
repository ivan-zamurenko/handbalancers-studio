"""Read-only public pages, rendered from approved copy with explicit locale."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates
from starlette.responses import HTMLResponse, RedirectResponse

from studio.accounts.entry import entry_destination
from studio.auth.dependencies import verified_profile
from studio.shared.i18n import get_locale

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[2] / "templates")
# Presentation prices in EUR minor units; never an entitlement or checkout source.
PLANS = (
    (
        "essential",
        "Essential",
        1999,
        "Самостійна практика без персонального розбору.",
        "Independent practice without individual reviews.",
        ("Конструктор програм", "Журнал занять", "Історія й метрики"),
        ("Program builder", "Training journal", "History and metrics"),
    ),
    (
        "plus",
        "Plus",
        4999,
        "AI аналізує відео. Щотижневої перевірки тренером немає.",
        "AI video feedback without weekly coach reviews.",
        (
            "Усе з Essential, а також",
            "План за вашими цілями",
            "Контрольні відео та звіти",
            "Адаптація тижня",
        ),
        (
            "Everything in Essential, plus",
            "A plan for your goals",
            "Check-in videos and reports",
            "Weekly adaptation",
        ),
    ),
    (
        "pro",
        "Pro",
        17999,
        "AI та особистий розбір із тренером щотижня.",
        "AI guidance with a weekly review by your coach.",
        ("Усе з Plus, а також", "Особиста щотижнева перевірка", "Відео й коментарі тренера"),
        ("Everything in Plus, plus", "Personal weekly review", "Coach video feedback and comments"),
    ),
    (
        "pro-plus",
        "Pro+",
        29999,
        "Увесь супровід Pro, дзвінки й особистий чат.",
        "All Pro support plus calls and private chat.",
        (
            "Усе з Pro, а також",
            "Два дзвінки по 30 хв за платіжний період",
            "Особистий чат у погоджених межах",
            "Детальне обговорення практики",
        ),
        (
            "Everything in Pro, plus",
            "Two 30-minute calls per billing period",
            "Personal chat within agreed limits",
            "In-depth practice discussions",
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
