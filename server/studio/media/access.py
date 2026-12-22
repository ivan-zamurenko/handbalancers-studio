"""Classify persisted, validated references. No registered network adapters by default."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from studio.media.adapters.base import Access, MediaAccessAdapter
from studio.shared.context import Actor


@dataclass(frozen=True, slots=True)
class Evidence:
    owner_id: UUID
    version_id: UUID
    source: str
    revoked: bool = False


def decide(
    actor: Actor,
    evidence: Evidence,
    *,
    adapters: Mapping[str, MediaAccessAdapter] | None = None,
    check_permission: Callable[[Actor, UUID], bool] | None = None,
) -> Access:
    """A trusted caller checks the current grant and generation for this version.

    The result is a status only. Check permissions again before any later use.
    """
    if (
        actor.user_id != evidence.owner_id
        or evidence.revoked is not False
        or not isinstance(evidence.version_id, UUID)
    ):
        return "unsupported"
    if evidence.source == "youtube":
        return "human_viewable"
    if evidence.source not in ("upload", "vimeo", "drive") or adapters is None:
        return "unsupported"
    adapter = adapters.get(evidence.source)
    if adapter is None:
        return "unsupported"
    if check_permission is None or check_permission(actor, evidence.version_id) is not True:
        return "needs_permission"
    result = adapter.inspect(owner_id=actor.user_id, version_id=evidence.version_id)
    if result in ("human_viewable", "ai_accessible", "needs_permission"):
        return result
    return "unsupported"
