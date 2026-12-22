"""Preconditions only. Never apply a proposal or return coach-only data here."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from studio.accounts.coach_access import require_client
from studio.billing.lifecycle import current_access, read_management
from studio.media.permissions import require_permission
from studio.shared.authorization import AccessDenied, require_owner
from studio.shared.context import Actor


@dataclass(frozen=True, slots=True)
class AiProposalContext:
    user_id: UUID
    subscription_revision: int
    permission_id: UUID
    policy_version: str


def require_current_plus(
    session: Session,
    actor: Actor,
    proposal: AiProposalContext,
    *,
    policy_version: str,
    ready: frozenset[str] = frozenset(),
) -> None:
    """Check billing and purpose again. This cannot replace the planner's revision checks."""
    require_owner(actor, proposal.user_id)
    access = current_access(session, actor, ready=ready)
    if (
        access.mode != "ai"
        or access.subscription_revision != proposal.subscription_revision
        or proposal.policy_version != policy_version
        or not isinstance(proposal.permission_id, UUID)
    ):
        raise AccessDenied
    require_permission(
        session,
        actor,
        purpose="personalization",
        policy_version=policy_version,
        grant_id=proposal.permission_id,
    )


def require_coach_control(
    web: Session,
    billing_reader: Session,
    actor: Actor,
    member_id: UUID,
    *,
    ready: frozenset[str] = frozenset(),
) -> None:
    """Read-only preflight. The coach's web role cannot query another user's billing.

    Use a trusted billing reader only for the subject verified by the current
    roster. Do not retain this result as authorization for a later plan write.
    """
    require_client(web, actor, member_id)
    subject = Actor(member_id)
    access = read_management(billing_reader, subject, ready=ready)
    if access.mode != "coach":
        raise AccessDenied
    require_client(web, actor, member_id)
