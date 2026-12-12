"""Validate the preregistered usability protocol, not the research outcome."""

import json
import re
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "docs/research/studio-user-validation.md"


def validate(path: Path) -> list[str]:
    if not path.is_file():
        return ["missing_protocol"]
    text = path.read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)
    if len(blocks) != 1:
        return ["one_protocol_manifest_required"]
    try:
        data = json.loads(blocks[0])
        errors = []
        for field in ("version", "status", "recruitment", "tasks", "criteria", "privacy"):
            if field not in data:
                errors.append(f"missing:{field}")
        if errors:
            return errors
        if data["version"] != 1 or data["status"] != "prepared_not_observed":
            errors.append("preparation_is_not_observation")
        recruitment = data["recruitment"]
        if (recruitment["interviews"], recruitment["usability"]) != (10, 5):
            errors.append("cohort_targets_changed")
        if recruitment["owner_in_denominator"] or not recruitment["separate_outreach_permission"]:
            errors.append("owner_or_outreach_boundary")
        tasks = data["tasks"]
        if [t["id"] for t in tasks] != [f"U{i}" for i in range(1, 7)]:
            errors.append("six_ordered_tasks_required")
        for task in tasks:
            if any(not task.get(k) for k in ("prompt", "start", "success", "timeout_seconds")):
                errors.append(f"incomplete_task:{task['id']}")
            if not 30 <= task["timeout_seconds"] <= 600:
                errors.append(f"invalid_timeout:{task['id']}")
            if f"### {task['id']}" not in text:
                errors.append(f"missing_participant_task:{task['id']}")
        for name, denominator in (
            ("shared_problem", 10),
            ("prior_effort", 10),
            ("unassisted_path", 5),
        ):
            criterion = data["criteria"][name]
            if (
                criterion["denominator"] != denominator
                or not 1 <= criterion["minimum"] <= denominator
            ):
                errors.append(f"invalid_criterion:{name}")
        if not data["criteria"]["critical_stop"] or not data["criteria"]["refusals_retained"]:
            errors.append("missing_stop_or_refusal_policy")
        if data.get("observations") != []:
            errors.append("prepared_protocol_must_not_claim_participants")
        privacy = data["privacy"]
        if (
            privacy["recording_required"]
            or privacy["real_video_required"]
            or not privacy["consent_required"]
        ):
            errors.append("invalid_consent_boundary")
        if not 1 <= privacy["notes_retention_days"] <= 90:
            errors.append("unbounded_retention")
        for anchor in (
            "interview-before-demo",
            "facilitator",
            "consent",
            "empty-log",
            "decision-rule",
        ):
            if f'id="{anchor}"' not in text:
                errors.append(f"missing_section:{anchor}")
        return errors
    except (ValueError, KeyError, TypeError) as exc:
        return [f"invalid_manifest:{type(exc).__name__}"]


if __name__ == "__main__":
    errors = validate(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
    print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False))
    raise SystemExit(bool(errors))
