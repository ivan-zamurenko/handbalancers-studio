"""Published catalog reads. Resolve the visible version before applying text filters."""

from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause
from studio.accounts.models import User
from studio.accounts.service import WebTransaction
from studio.billing.entitlements import evaluate_entitlements, load_subscription
from studio.catalog.demonstrations import example
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor


def _access(session: Session, actor: Actor) -> None:
    role = session.scalar(select(User.role).where(User.id == actor.user_id, User.is_active))
    if role == "coach":
        return
    if role != "member":
        raise AccessDenied
    # Same reference instant as the database view, including the last millisecond
    # of a paid period. Both entitlement checks use the authenticated actor.
    access = evaluate_entitlements(
        actor=actor,
        subscription=load_subscription(session, actor),
        now=session.execute(text("SELECT transaction_timestamp()")).scalar_one(),
        ready=frozenset({"published_catalog"}),
    )
    if "published_catalog" not in access.capabilities:
        raise SubscriptionRequired


def browse_statement(
    *, query: str, category: str | None, locale: str, cursor: UUID | None, limit: int
) -> TextClause:
    return text("""
WITH latest AS (
    SELECT DISTINCT ON (exercise_id) *
    FROM studio.published_catalog
    WHERE CAST(:cursor AS uuid) IS NULL OR exercise_id > :cursor
    ORDER BY exercise_id, version_number DESC
)
SELECT v.exercise_id AS id, v.version_id, v.version_number, v.tracking_kind, v.category_codes,
       t->>'title' AS title
FROM latest AS v
CROSS JOIN LATERAL jsonb_array_elements(v.translations_snapshot) AS t
WHERE t->>'locale'=:locale
  AND (CAST(:category AS text) IS NULL OR :category=ANY(v.category_codes))
  AND strpos(lower(t->>'title'),lower(:needle)) > 0
ORDER BY v.exercise_id
LIMIT :size
""").bindparams(
        cursor=cursor, category=category, locale=locale, needle=query.strip(), size=limit + 1
    )


def browse(
    transaction: WebTransaction,
    actor: Actor,
    *,
    query: str,
    category: str | None,
    locale: str,
    cursor: UUID | None,
    limit: int,
) -> dict:
    with transaction(actor) as session:
        _access(session, actor)
        page = (
            session.execute(
                browse_statement(
                    query=query, category=category, locale=locale, cursor=cursor, limit=limit
                )
            )
            .mappings()
            .all()
        )
        return {
            "items": [dict(row) for row in page[:limit]],
            "next": page[limit - 1]["id"] if len(page) > limit else None,
        }


def detail(
    transaction: WebTransaction, actor: Actor, exercise_id: UUID, version: int, locale: str
) -> dict:
    with transaction(actor) as session:
        _access(session, actor)
        item = (
            session.execute(
                text("""
SELECT v.exercise_id AS id, v.version_id, v.version_number, v.tracking_kind, v.category_codes,
       v.approved_demo, t->>'title' AS title, t->>'instructions' AS instructions, t->>'coaching_cues' AS coaching_cues
FROM studio.published_catalog AS v
CROSS JOIN LATERAL jsonb_array_elements(v.translations_snapshot) AS t
WHERE v.exercise_id=:exercise AND v.version_number=:version AND t->>'locale'=:locale
"""),
                {"exercise": exercise_id, "version": version, "locale": locale},
            )
            .mappings()
            .one_or_none()
        )
        if item is None:
            raise ResourceHidden
        result = dict(item)
        result["demonstration"] = example(result.pop("approved_demo"))
        return result
