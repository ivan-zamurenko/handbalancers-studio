"""Commit an owned intent before the network; retries retain the same provider key."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from studio.accounts.onboarding import setup_required
from studio.accounts.service import WebTransaction
from studio.billing.catalog import PLANS
from studio.shared.context import Actor

BillingTransaction = Callable[[], AbstractContextManager[Session]]
ACTIVE_STATES = ("creating", "open", "pending", "needs_reconcile")


class CheckoutConflict(ValueError):
    pass


class CheckoutForbidden(ValueError):
    pass


class CheckoutNotFound(ValueError):
    pass


class BillingRateLimited(ValueError):
    pass


def lock_customer(session: Session, user_id: UUID) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:u,13))"), {"u": str(user_id)}
    )


def view(row: Any) -> dict[str, Any]:
    return {
        name: row[name]
        for name in (
            "id",
            "plan_code",
            "state",
            "checkout_url",
            "expires_at",
            "trial_enabled",
            "idempotency_key",
        )
    }


class CheckoutService:
    def __init__(
        self,
        *,
        transaction: BillingTransaction,
        web_transaction: WebTransaction,
        gateway: Any,
        origin: str,
    ):
        self.transaction = transaction
        self.web_transaction = web_transaction
        self.gateway = gateway
        self.origin = origin.rstrip("/")

    def begin(
        self, actor: Actor, *, plan_code: str, terms_version: str, key: str
    ) -> dict[str, Any]:
        if plan_code not in PLANS or terms_version != "test-v1" or not 1 <= len(key) <= 128:
            raise CheckoutForbidden()
        if setup_required(self.web_transaction, actor):
            raise CheckoutForbidden()
        now = datetime.now(UTC)
        lease = uuid4()
        with self.transaction() as session:
            lock_customer(session, actor.user_id)
            row: Any = (
                session.execute(
                    text(
                        "SELECT * FROM studio.checkout_attempts WHERE user_id=:u AND idempotency_key=:k"
                    ),
                    {"u": actor.user_id, "k": key},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                row = (
                    session.execute(
                        text(
                            "SELECT * FROM studio.checkout_attempts WHERE user_id=:u AND state IN ('creating','open','pending','needs_reconcile')"
                        ),
                        {"u": actor.user_id},
                    )
                    .mappings()
                    .one_or_none()
                )
            if row is not None:
                if row["idempotency_key"] != key:
                    raise CheckoutConflict()
                if (row["plan_code"], row["terms_version"]) != (plan_code, terms_version):
                    raise CheckoutConflict()
                if row["state"] != "creating":
                    return view(row)
            else:
                if session.scalar(
                    text(
                        "SELECT 1 FROM studio.subscriptions WHERE user_id=:u AND status NOT IN ('canceled','incomplete_expired')"
                    ),
                    {"u": actor.user_id},
                ):
                    raise CheckoutConflict()
                row = (
                    session.execute(
                        text(
                            "INSERT INTO studio.checkout_attempts (id,user_id,idempotency_key,plan_code,terms_version,expires_at) VALUES (:i,:u,:k,:p,:t,:e) RETURNING *"
                        ),
                        {
                            "i": uuid4(),
                            "u": actor.user_id,
                            "k": key,
                            "p": plan_code,
                            "t": terms_version,
                            "e": now + timedelta(hours=2),
                        },
                    )
                    .mappings()
                    .one()
                )
                from studio.billing.trials import reserve

                trial_enabled = reserve(session, actor.user_id, row["id"], plan_code)
                session.execute(
                    text("UPDATE studio.checkout_attempts SET trial_enabled=:t WHERE id=:i"),
                    {"t": trial_enabled, "i": row["id"]},
                )
                row = {**row, "trial_enabled": trial_enabled}
            attempt = dict(row)
            # DB time, a short transaction, and a durable claim shared by workers.
            # Replays already open return above without spending another budget.
            if attempt["expires_at"] < now + timedelta(minutes=30):
                raise CheckoutConflict()
            busy = session.scalar(
                text(
                    "SELECT provider_lease_until > clock_timestamp() "
                    "FROM studio.checkout_attempts WHERE id=:id"
                ),
                {"id": attempt["id"]},
            )
            if busy:
                return view(attempt)
            claimed = session.scalar(
                text("""
UPDATE studio.checkout_attempts SET
 provider_attempts=CASE WHEN provider_window <= clock_timestamp()-interval '1 minute'
   THEN 1 ELSE provider_attempts+1 END,
 provider_window=CASE WHEN provider_window <= clock_timestamp()-interval '1 minute'
   THEN clock_timestamp() ELSE provider_window END,
 provider_lease_token=:token, provider_lease_until=clock_timestamp()+interval '60 seconds'
WHERE id=:id AND (provider_lease_until IS NULL OR provider_lease_until<=clock_timestamp())
 AND (provider_attempts<5 OR provider_window<=clock_timestamp()-interval '1 minute')
RETURNING id
"""),
                {"token": lease, "id": attempt["id"]},
            )
            if claimed is None:
                raise BillingRateLimited()
            customer = session.scalar(
                text("SELECT provider_customer_id FROM studio.billing_customers WHERE user_id=:u"),
                {"u": actor.user_id},
            )
        try:
            return self._create(actor, attempt, customer, lease)
        finally:
            with self.transaction() as session:
                session.execute(
                    text(
                        "UPDATE studio.checkout_attempts SET provider_lease_token=NULL, "
                        "provider_lease_until=NULL WHERE id=:id AND provider_lease_token=:token"
                    ),
                    {"id": attempt["id"], "token": lease},
                )

    def _create(self, actor: Actor, attempt: dict[str, Any], customer: str | None, lease: UUID):
        if customer is None:
            customer = self.gateway.create_customer(actor.user_id)
            with self.transaction() as session:
                session.execute(
                    text(
                        "INSERT INTO studio.billing_customers(user_id,provider_customer_id) VALUES(:u,:c) ON CONFLICT(user_id) DO NOTHING"
                    ),
                    {"u": actor.user_id, "c": customer},
                )
                stored = session.scalar(
                    text(
                        "SELECT provider_customer_id FROM studio.billing_customers WHERE user_id=:u"
                    ),
                    {"u": actor.user_id},
                )
                if stored != customer:
                    raise CheckoutConflict()
        result = self.gateway.create_checkout(
            attempt_id=attempt["id"],
            customer_id=customer,
            plan_code=attempt["plan_code"],
            trial=attempt["trial_enabled"],
            origin=self.origin,
            expires_at=int(attempt["expires_at"].timestamp()),
        )
        with self.transaction() as session:
            session.execute(
                text(
                    "UPDATE studio.checkout_attempts SET provider_session_id=:s,checkout_url=:url,state='open' "
                    "WHERE id=:i AND user_id=:u AND state='creating' "
                    "AND provider_lease_token=:token AND provider_lease_until>clock_timestamp()"
                ),
                {
                    "s": result["id"],
                    "url": result["url"],
                    "i": attempt["id"],
                    "u": actor.user_id,
                    "token": lease,
                },
            )
        return self.get(actor, attempt["id"])

    def get(self, actor: Actor, attempt_id: UUID) -> dict[str, Any]:
        with self.transaction() as session:
            row = (
                session.execute(
                    text("SELECT * FROM studio.checkout_attempts WHERE id=:i AND user_id=:u"),
                    {"i": attempt_id, "u": actor.user_id},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise CheckoutNotFound()
            return view(row)
