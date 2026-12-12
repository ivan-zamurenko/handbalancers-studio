"""Bound provider starts and fence Checkout creation without long transactions."""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE studio.billing_customers
 ADD COLUMN portal_window timestamptz NOT NULL DEFAULT now(),
 ADD COLUMN portal_attempts integer NOT NULL DEFAULT 0,
 ADD CONSTRAINT ck_customer_portal_attempts CHECK(portal_attempts BETWEEN 0 AND 3),
 ADD CONSTRAINT ck_customer_portal_window CHECK(isfinite(portal_window));
GRANT UPDATE(portal_window,portal_attempts) ON studio.billing_customers TO studio_worker;
ALTER TABLE studio.checkout_attempts
 ADD COLUMN provider_window timestamptz NOT NULL DEFAULT now(),
 ADD COLUMN provider_attempts integer NOT NULL DEFAULT 0,
 ADD COLUMN provider_lease_token uuid,
 ADD COLUMN provider_lease_until timestamptz,
 ADD CONSTRAINT ck_checkout_provider_attempts CHECK(provider_attempts BETWEEN 0 AND 5),
 ADD CONSTRAINT ck_checkout_provider_window CHECK(isfinite(provider_window)),
 ADD CONSTRAINT ck_checkout_provider_lease CHECK(
   (provider_lease_token IS NULL AND provider_lease_until IS NULL) OR
   (provider_lease_token IS NOT NULL AND provider_lease_until IS NOT NULL
    AND isfinite(provider_lease_until)));
""")


def downgrade() -> None:
    raise RuntimeError("Billing resource budgets require a forward repair")
