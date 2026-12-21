"""Owner-defined identifiers below are synthetic and never prescribe a load."""

import pytest
from studio.catalog import publishing


def snapshot(data=None, kind="duration", version=1):
    return publishing.planning_metadata.snapshot(kind, data, schema_version=version)


def test_unknown_metadata_explicit():
    assert snapshot().model_dump(mode="json", exclude_defaults=True) == {"completeness": "unknown"}
    assert snapshot({"completeness": "unknown"}) == snapshot()
    assert snapshot({"completeness": "partial", "tags": ["fixture"]}).constraints == ()


def test_versioned_metadata():
    data = {
        "completeness": "complete",
        "tags": ["fixture"],
        "constraints": [{"code": "synthetic", "unit": "duration_ms"}],
    }
    saved = snapshot(data)
    data["tags"].clear()
    data["constraints"][0]["code"] = "changed"
    assert saved.tags == ("fixture",)
    assert saved.constraints[0].code == "synthetic"
    with pytest.raises(ValueError):
        saved.constraints[0].unit = "reps"
    assert snapshot(saved.model_dump(mode="json")) == saved
    for invalid in [True, 1.0, "1", 2]:
        with pytest.raises(ValueError):
            snapshot(data, version=invalid)


@pytest.mark.parametrize("kind", ["reps", "duration", "reps_load"])
def test_no_invented_thresholds(kind):
    current = snapshot(kind=kind)
    assert current.tags == () and current.constraints == ()
    assert current.completeness == "unknown"
    with pytest.raises(ValueError):
        snapshot({"completeness": "complete", "threshold": 10, "tags": ["test"]}, kind)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"completeness": "complete"},
        {"completeness": "unknown", "tags": ["fixture"]},
        {"completeness": "unknown", "allow_stacking": True},
        {"completeness": "verified", "tags": ["fixture"]},
        {"completeness": "partial", "tags": ["fixture", "fixture"]},
        {"completeness": "complete", "tags": ["bad tag"]},
        {"completeness": "complete", "constraints": [{"code": "test", "unit": "reps"}]},
        {"completeness": "complete", "constraints": [{"code": "test", "unit": "seconds"}]},
        {
            "completeness": "complete",
            "constraints": [{"code": "test", "unit": "duration_ms", "value": 10}],
        },
        {"completeness": "complete", "constraints": [{"code": "x", "unit": "duration_ms"}] * 2},
    ],
)
def test_metadata_schema_validation(data):
    with pytest.raises(ValueError):
        snapshot(data)


def test_constraint_unit_matches_measurement():
    for kind, unit in (("reps", "reps"), ("reps_load", "load_kg"), ("reps_load", "reps")):
        data = {"completeness": "partial", "constraints": [{"code": "fixture", "unit": unit}]}
        assert snapshot(data, kind).constraints[0].unit == unit
    with pytest.raises(ValueError):
        snapshot(kind="invalid")
