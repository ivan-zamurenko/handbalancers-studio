"""Measurements are validated against a trusted prescription, never a caller's claimed kind."""

from decimal import Decimal
from importlib.util import find_spec

import pytest


@pytest.fixture
def api():
    assert find_spec("studio.catalog.measurements"), "measurement validation missing"
    from studio.catalog import measurements

    return measurements


def actual(api, kind="reps", side_mode="none", side="none", status="completed", **values):
    return api.validate_actual(kind, side_mode, {"status": status, "side": side, **values})


def test_duration_integer_ms(api):
    assert api.seconds_to_ms("12.345") == 12345
    assert api.seconds_to_ms("0.01") == 10
    assert api.seconds_to_ms(0) == 0
    assert actual(api, "duration", duration_ms=12345).duration_ms == 12345
    for bad in (12.5, "1", False, -1, 2**63):
        with pytest.raises(ValueError):
            actual(api, "duration", duration_ms=bad)
    for bad in ("12,345", "1.0001", "1e4", "-1", True, 1.2, "NaN", "9223372036854775.808"):
        with pytest.raises(ValueError):
            api.seconds_to_ms(bad)


def test_reps_not_duration(api):
    for body in (
        {"reps": 1},
        {"reps": 0, "duration_ms": 0},
        {"duration_ms": 1, "load_kg": 0},
        {"duration_ms": 0, "tracking_kind": "reps"},
        {"duration_ms": 1, "distance": 2},
    ):
        with pytest.raises(ValueError):
            actual(api, "duration", **body)
    for bad in ("1", 1.25, True, -1, 2**31):
        with pytest.raises(ValueError):
            actual(api, reps=bad)
    with pytest.raises(ValueError):
        actual(api, "unsupported", reps=1)


def test_zero_not_missing(api):
    assert actual(api, reps=0).reps == 0
    assert actual(api, "duration", duration_ms=0).duration_ms == 0
    assert actual(api, status="skipped").reps is None
    for body in ({}, {"reps": None}, {"status": "skipped", "reps": 0}, {"status": "pending"}):
        with pytest.raises(ValueError):
            actual(api, **body)


def test_load_nonnegative(api):
    assert actual(api, "reps_load", reps=1, load_kg="1.25").load_kg == Decimal("1.25")
    assert actual(api, "reps_load", reps=0, load_kg=0).load_kg == Decimal(0)
    for bad in (-1, "-0.1", None, True, "NaN", "Inf", "1,5", "1__8", "1._2", "1e2", "1e999999999"):
        with pytest.raises(ValueError):
            actual(api, "reps_load", reps=1, load_kg=bad)
    with pytest.raises(ValueError):
        actual(api, "reps_load", reps=1)


@pytest.mark.parametrize(
    ("mode", "sides"),
    [("none", {"none"}), ("bilateral", {"both"}), ("per_side", {"left", "right"})],
)
def test_side_consistency(api, mode, sides):
    for side in ("left", "right", "both", "none", "unknown", None):
        if side in sides:
            assert actual(api, side_mode=mode, side=side, reps=1).side == side
        else:
            with pytest.raises(ValueError):
                actual(api, side_mode=mode, side=side, reps=1)
    with pytest.raises(ValueError):
        actual(api, side_mode="unknown", status="skipped")
