"""Validate the editorial index only. Does not publish or prescribe workouts."""

import csv
import re
from collections import Counter
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[1] / "docs/content"


def read_rows(path, fields):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="|", strict=True)
        if reader.fieldnames != fields.split():
            raise ValueError(f"{path.name}: unexpected header")
        rows = list(reader)
    ids = set()
    for row in rows:
        key = row["id"]
        if None in row or not all(v and v.strip() for v in row.values()):
            raise ValueError(f"{key}: incomplete row")
        if key in ids or not re.fullmatch(r"[a-z]+(-[a-z]+)*", key):
            raise ValueError(f"{key}: duplicate or invalid id")
        ids.add(key)
        if row["status"] != "draft" or row["level"] not in {"1", "2", "3", "4"}:
            raise ValueError(f"{key}: invalid status or level")
        for field, value in row.items():
            if field.endswith("_uk") and not re.search("[А-Яа-яІіЇїЄє]", value):
                raise ValueError(f"{key}: missing Ukrainian")
            if field.endswith("_en") and (
                not re.search("[A-Za-z]", value) or re.search("[А-Яа-яІіЇїЄє]", value)
            ):
                raise ValueError(f"{key}: missing English")
    return rows


def validate(root=ROOT):
    exercises = read_rows(
        root / "exercises.csv",
        "id status level name_uk name_en cue_uk cue_en tracking shot_uk file",
    )
    programs = read_rows(
        root / "programmes.csv",
        "id status level name_uk name_en aim_uk aim_en needs_uk needs_en start practice review",
    )
    if Counter(row["level"] for row in programs) != dict.fromkeys("1234", 3):
        raise ValueError("need three programmes per level")
    route_source = Path(__file__).resolve().parents[1] / "server/studio/public/levels.py"
    routes = run_path(str(route_source))["LEVELS"]
    expected = {
        (str(number), uk, en)
        for number, route in enumerate(routes, 1)
        for (uk, en), _ in route.sessions
    }
    names = {(row["level"], row["name_uk"], row["name_en"]) for row in programs}
    if names != expected or len(expected) != len(programs):
        raise ValueError("unmatched route topics in draft programmes")
    levels = {}
    for ex in exercises:
        key = ex["id"]
        if ex["file"] != f"{key}-v1.mp4" or ex["tracking"] not in {"reps", "duration"}:
            raise ValueError(f"{key}: recording or tracking mismatch")
        levels[key] = int(ex["level"])
    seen = set()
    used = set()
    for row in programs:
        for phase in ("start", "practice", "review"):
            sequence = tuple(row[phase].split())
            if len(set(sequence)) != len(sequence) or len(sequence) < 3 or sequence in seen:
                raise ValueError(f"{row['id']}: repeated or incomplete session")
            seen.add(sequence)
            for key in sequence:
                if key not in levels or levels[key] > int(row["level"]):
                    raise ValueError(f"{row['id']}: unknown or higher-level exercise {key}")
                used.add(key)
    if levels.keys() != used:
        raise ValueError(f"unassigned exercises: {levels.keys() - used}")
    return len(programs), len(seen), len(used)


if __name__ == "__main__":
    try:
        programmes, sessions, videos = validate()
    except (ValueError, OSError, csv.Error) as error:
        raise SystemExit(str(error)) from None
    print(f"Draft only: {programmes} programmes, {sessions} sessions, {videos} planned clips")
