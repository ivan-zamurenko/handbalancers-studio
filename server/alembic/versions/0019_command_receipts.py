"""Success receipts for local transactional commands."""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio_private.idempotency_records (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id uuid NOT NULL REFERENCES studio.users(id),
    operation text NOT NULL CHECK (operation COLLATE "C" ~ '^[A-Za-z0-9._-]{1,96}$'),
    idempotency_key text NOT NULL CHECK (idempotency_key COLLATE "C" ~ '^[!-~]{1,128}$'),
    request_hash text NOT NULL CHECK (request_hash ~ '^[0-9a-f]{64}$'),
    status text NOT NULL DEFAULT 'completed' CHECK (status = 'completed'),
    response_resource_id uuid NOT NULL,
    response_code smallint NOT NULL CHECK (response_code BETWEEN 200 AND 299),
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (isfinite(expires_at) AND expires_at > created_at),
    CONSTRAINT uq_command_receipt UNIQUE (actor_user_id, operation, idempotency_key)
)
""")
    op.execute("ALTER TABLE studio_private.idempotency_records ENABLE ROW LEVEL SECURITY")
    # Keep studio_private inaccessible. Bind reads AND inserts through this view
    # to the actor of the current application transaction.
    op.execute("""
CREATE VIEW studio.command_receipts WITH (security_barrier = true) AS
SELECT actor_user_id, operation, idempotency_key, request_hash,
       response_resource_id, response_code, expires_at
FROM studio_private.idempotency_records
WHERE actor_user_id = NULLIF(pg_catalog.current_setting('studio.user_id', true), '')::uuid
WITH LOCAL CHECK OPTION
""")
    op.execute("""
REVOKE ALL ON studio_private.idempotency_records, studio.command_receipts
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT, INSERT ON studio.command_receipts TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve command receipts and use forward repair")
