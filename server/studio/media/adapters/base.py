"""Contract for inspecting an exact authorized version. No download or sharing methods."""

from typing import Literal, Protocol
from uuid import UUID

Access = Literal["human_viewable", "ai_accessible", "needs_permission", "unsupported"]


class MediaAccessAdapter(Protocol):
    def inspect(self, *, owner_id: UUID, version_id: UUID) -> Access: ...
