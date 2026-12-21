"""Audit delivery prerequisites only. A successful scope check never admits a cohort."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "auth": "S17-01",
    "owner": "S05-05 S05-06 S05-07",
    "paid": "S13-07 S16-14",
    "delivery": "S16-06 S16-08 S16-14",
    "builder": "S07-09 S06-08",
    "practice": "S09-06 S09-10",
    "review": "S10-09 S11-13",
    "privacy": "S02-08 S14-01 S16-04",
    "video": "S10-13 S17-02",
    "lifecycle": "S10-14 S14-02 S14-03",
    "recovery": "S09-08 S09-09",
    "a11y": "S16-01",
    "security": "S16-02 S16-13",
    "backup": "S16-07",
    "operations": "S16-03 S16-05",
}


def validate(root: Path) -> list[str]:
    path = root / "docs/verification/pilot-delivery-scope.md"
    if not path.is_file():
        return ["missing_scope"]
    rows = {}
    for line in path.read_text().splitlines():
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) == 3 and cells[0] in REQUIRED:
                if cells[0] in rows:
                    return ["duplicate_check"]
                rows[cells[0]] = cells[1:]
    tasks = {t["id"]: t for t in json.loads((root / "roadmap/tasks.json").read_text())["tasks"]}
    errors = []
    ancestors: set[str] = set()
    pending = list(tasks["S17-06"]["depends_on"])
    while pending:
        task = pending.pop()
        if task not in ancestors:
            ancestors.add(task)
            pending.extend(tasks[task]["depends_on"])
    for name, ids in REQUIRED.items():
        declared, evidence = rows.get(name, ("", ""))
        if declared != ids or not evidence or not set(ids.split()) <= ancestors:
            errors.append(f"missing_check:{name}")
    for child, parent in (
        ("S06-08", "S07-09"),
        ("S17-05", "S17-04"),
        ("S08-01", "S07-09"),
        ("S09-07", "S09-06"),
        ("S16-01", "S14-09"),
        ("S17-01", "S16-08"),
        ("S17-02", "S16-08"),
    ):
        if parent not in tasks[child]["depends_on"]:
            errors.append(f"reaudit_dependency:{child}")
    for task, gates in {
        "S16-07": "G_INFRA_TEST",
        "S16-14": "G_PRIVACY G_INFRA_TEST",
        "S17-01": "G_AUTH_PROVIDERS G_SMTP",
        "S17-02": "G_VIDEO G_PRIVACY",
        "S17-06": "G_PRIVACY G_VIDEO G_METHOD G_RULES G_PRODUCTION",
        "S17-03": "G_AI_QUALITY G_PRIVACY G_METHOD G_RULES G_VIDEO",
        "S17-04": "G_COMMERCE G_STRIPE_TEST G_SMTP",
        "S17-05": "G_PRODUCTION",
        "S15-03": "G_PROPLUS",
    }.items():
        if not set(gates.split()) <= set(tasks[task]["gates"]):
            errors.append(f"missing_gate:{task}")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", action="store_true", required=True)
    parser.parse_args()
    failures = validate(ROOT)
    if failures:
        raise SystemExit(", ".join(failures))
    print("Scope checked. No cohort, deployment or sale authorized.")
