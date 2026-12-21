"""Permit a coach to store a demonstration link on an owned draft."""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "GRANT INSERT (draft_demo_url), UPDATE (draft_demo_url) ON studio.exercises TO studio_web"
    )


def downgrade() -> None:
    raise RuntimeError("Preserve draft functionality and use forward repair")
