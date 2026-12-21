"""Wire units are integer counts, integer milliseconds and decimal kilograms."""

import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

TrackingKind = Literal["reps", "duration", "reps_load"]
SideMode = Literal["none", "bilateral", "per_side"]
Side = Literal["none", "both", "left", "right"]
MAX_MS = 2**63 - 1


class Actual(BaseModel):
    """Parse with validate_actual for the slot's server-side kind and side mode."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    status: Literal["completed", "skipped"]
    side: Side
    reps: StrictInt | None = Field(default=None, ge=0, le=2**31 - 1)
    duration_ms: StrictInt | None = Field(default=None, ge=0, le=MAX_MS)
    load_kg: Decimal | None = None

    @field_validator("load_kg", mode="before")
    @classmethod
    def decimal_text(cls, value: object) -> object:
        if isinstance(value, str) and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("Expected decimal kilograms")
        return value

    @field_validator("load_kg")
    @classmethod
    def numeric_range(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        # Stay within PostgreSQL NUMERIC, even for an exponent in compact input.
        exponent = value.as_tuple().exponent
        if (
            not isinstance(exponent, int)
            or value < 0
            or value.adjusted() >= 131072
            or exponent < -16383
        ):
            raise ValueError("Invalid kilograms")
        return value
