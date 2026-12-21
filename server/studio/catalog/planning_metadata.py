"""Descriptive owner tags and references only. No rule authorisation or limits."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from studio.catalog.measurements import _METRICS
from studio.catalog.schemas import TrackingKind

SCHEMA_VERSION = 1
Code = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_-]{0,63}$")]


class Constraint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    code: Code
    unit: Literal["reps", "duration_ms", "load_kg"]


class PlanningMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    completeness: Literal["unknown", "partial", "complete"]
    tags: tuple[Code, ...] = Field(default=(), max_length=32)
    constraints: tuple[Constraint, ...] = Field(default=(), max_length=32)


def snapshot(
    kind: TrackingKind, data: object = None, *, schema_version: int = SCHEMA_VERSION
) -> PlanningMetadata:
    """Validate a version with its server-resolved measurement, without applying rules."""
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION or kind not in _METRICS:
        raise ValueError("Unsupported planning schema or measurement")
    metadata = PlanningMetadata.model_validate(
        {"completeness": "unknown"} if data is None else data
    )
    if bool(metadata.tags or metadata.constraints) != (metadata.completeness != "unknown"):
        raise ValueError("Inconsistent metadata completeness")
    codes = {item.code for item in metadata.constraints}
    if len(codes) != len(metadata.constraints) or len(set(metadata.tags)) != len(metadata.tags):
        raise ValueError("Duplicate constraint or tag")
    if any(item.unit not in _METRICS[kind] for item in metadata.constraints):
        raise ValueError("Constraint unit does not match exercise")
    return metadata
