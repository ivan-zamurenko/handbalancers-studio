"""Validate one actual result against server-resolved slot metadata."""

import re

from studio.catalog.schemas import MAX_MS, Actual, SideMode, TrackingKind

_SIDES = {"none": {"none"}, "bilateral": {"both"}, "per_side": {"left", "right"}}
_METRICS = {"reps": {"reps"}, "duration": {"duration_ms"}, "reps_load": {"reps", "load_kg"}}


def seconds_to_ms(seconds: int | str) -> int:
    """Convert decimal seconds exactly at the input boundary, without rounding."""
    if type(seconds) not in (int, str) or not re.fullmatch(
        r"[0-9]{1,16}(?:\.[0-9]{1,3})?", str(seconds)
    ):
        raise ValueError("Expected seconds with at most three decimal places")
    whole, _, fraction = str(seconds).partition(".")
    ms = int(whole) * 1000 + int(fraction.ljust(3, "0"))
    if ms > MAX_MS:
        raise ValueError("Duration exceeds storage range")
    return ms


def validate_actual(kind: TrackingKind, side_mode: SideMode, payload: dict[str, object]) -> Actual:
    """A missing record stays absent. A recorded zero is an explicit measurement."""
    result = Actual.model_validate(payload)
    if kind not in _METRICS or result.side not in _SIDES.get(side_mode, set()):
        raise ValueError("Unsupported measurement or side")
    required = _METRICS[kind] if result.status == "completed" else set()
    recorded = {
        key for key in ("reps", "duration_ms", "load_kg") if getattr(result, key) is not None
    }
    if required != recorded:
        raise ValueError("Values do not match the prescribed measurement")
    return result
