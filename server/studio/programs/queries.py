"""Program lists and one coherent tree snapshot per read."""

from uuid import UUID

from sqlalchemy import text
from studio.accounts.service import WebTransaction
from studio.catalog.demonstrations import example
from studio.catalog.queries import _access
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor


def browse(
    transaction: WebTransaction,
    actor: Actor,
    *,
    mine: bool,
    query: str,
    cursor: UUID | None,
    limit: int,
) -> dict:
    with transaction(actor) as session:
        _access(session, actor)
        page = (
            session.execute(
                text("""
WITH latest AS (
    SELECT DISTINCT ON (id) * FROM studio.available_program_versions
    WHERE (CAST(:cursor AS uuid) IS NULL OR id>:cursor)
      AND CASE WHEN :mine THEN mine ELSE visibility='catalog' AND publication_state='published' END
    ORDER BY id, version_number DESC
)
SELECT * FROM latest WHERE strpos(lower(title),lower(:needle))>0 ORDER BY id LIMIT :size
"""),
                {"cursor": cursor, "mine": mine, "needle": query.strip(), "size": limit + 1},
            )
            .mappings()
            .all()
        )
        return {
            "items": [dict(item) for item in page[:limit]],
            "next": page[limit - 1]["id"] if len(page) > limit else None,
        }


def tree(transaction: WebTransaction, actor: Actor, version_id: UUID) -> dict:
    with transaction(actor) as session:
        _access(session, actor)
        rows = session.execute(
            text("""
SELECT to_jsonb(v) AS metadata, r.*,
       EXISTS (SELECT FROM studio.published_catalog c
               WHERE c.version_id=r.exercise_version_id AND c.exercise_id=r.exercise_id)
           AS available
FROM studio.available_program_versions v
LEFT JOIN studio.available_program_rows r ON r.version_id=v.version_id
WHERE v.version_id=:version
ORDER BY r.week_number,r.workout_position,r.block_position,r.exercise_position
"""),
            {"version": version_id},
        ).mappings()
        result = None
        workout = block = None
        for row in rows:
            if result is None:
                result = {**row["metadata"], "workouts": []}
            if row["workout_id"] is None:
                continue
            if workout is None or workout["id"] != row["workout_id"]:
                workout = {
                    "id": row["workout_id"],
                    "week_number": row["week_number"],
                    "position": row["workout_position"],
                    "titles": row["titles"],
                    "planned_minutes": row["planned_minutes"],
                    "standalone_allowed": row["standalone_allowed"],
                    "blocks": [],
                }
                result["workouts"].append(workout)
            if row["block_id"] is None:
                continue
            if block is None or block["id"] != row["block_id"]:
                block = {
                    "id": row["block_id"],
                    "position": row["block_position"],
                    "title": row["block_title"],
                    "block_kind": row["block_kind"],
                    "exercises": [],
                }
                workout["blocks"].append(block)
            if row["prescription_id"] is None:
                continue
            exercise = {
                "id": row["prescription_id"],
                "exercise_id": row["exercise_id"],
                "exercise_version_id": row["exercise_version_id"],
                "position": row["exercise_position"],
                "side_mode": row["side_mode"],
                "notes_snapshot": row["notes_snapshot"],
                "tracking_kind": row["tracking_kind"],
                "available": row["available"],
                "demo": example(row["approved_demo"]),
                "translations": {tr["locale"]: tr for tr in row["translations_snapshot"]},
                "targets": row["targets"],
            }
            block["exercises"].append(exercise)
        if result is None:
            raise ResourceHidden
        return result
