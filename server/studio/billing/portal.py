"""Resolve the actor's customer locally before creating a short-lived portal link."""

from sqlalchemy import text

from studio.billing.checkout import BillingRateLimited, CheckoutNotFound, CheckoutService
from studio.shared.context import Actor


def create_portal(service: CheckoutService, actor: Actor) -> dict[str, str]:
    with service.transaction() as session:
        customer = session.scalar(
            text("SELECT provider_customer_id FROM studio.billing_customers WHERE user_id=:u"),
            {"u": actor.user_id},
        )
        if customer is None:
            raise CheckoutNotFound()
        allowed = session.scalar(
            text("""
UPDATE studio.billing_customers SET
 portal_attempts=CASE WHEN portal_window<=clock_timestamp()-interval '1 minute'
   THEN 1 ELSE portal_attempts+1 END,
 portal_window=CASE WHEN portal_window<=clock_timestamp()-interval '1 minute'
   THEN clock_timestamp() ELSE portal_window END
WHERE user_id=:u AND (portal_attempts<3 OR portal_window<=clock_timestamp()-interval '1 minute')
RETURNING user_id
"""),
            {"u": actor.user_id},
        )
        if allowed is None:
            raise BillingRateLimited()
    # No transaction or customer identifier is carried from the browser.
    return {"url": service.gateway.create_portal(customer, service.origin + "/subscription")}
