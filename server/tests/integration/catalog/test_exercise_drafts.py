"""Exercise drafts use a real web role, operator coach grants and a synthetic local category."""

import csv
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from studio.accounts import roles

from server.tests.integration.database import test_auth_storage as storage
from server.tests.integration.onboarding import test_coach_access as support
from server.tests.support.actors import role_session

database_engine = storage.database_engine
storage_db = storage.storage_db
flow = support.flow
device = support.device
coach = support.coach
URL = "/api/coach/exercises"
DRAFT = {
    "tracking_kind": "reps",
    "translations": [
        {"locale": "uk", "title": "Підйом на носки", "instructions": "Тримайте опору."},
        {"locale": "en", "title": "Heel raise", "instructions": "Hold a support."},
    ],
}


def create(client, payload=DRAFT):
    response = client.post(URL, json=payload)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_coach_create_draft(coach):
    client, db, actor, _ = coach
    draft = create(client)
    assert draft["revision"] == 1
    path = f"{URL}/{draft['id']}"
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == draft
    assert {tr["locale"] for tr in draft["translations"]} == {"uk", "en"}
    with db.connect() as conn:
        assert conn.execute(
            text("SELECT created_by_user_id,row_version FROM studio.exercises WHERE id=:id"),
            {"id": draft["id"]},
        ).one() == (actor, 1)
    assert (
        client.post(URL, json={**DRAFT, "created_by_user_id": str(storage.USER)}).status_code == 422
    )
    assert client.post(URL, json=DRAFT, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.get(f"{URL}/{uuid4()}").status_code == 404


def test_member_cannot_edit_catalog(coach):
    client, db, actor, auth_id = coach
    draft = create(client)
    path = f"{URL}/{draft['id']}"
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    assert client.post(URL, json=DRAFT).status_code == 403
    assert client.get(path).status_code == 403
    assert (
        client.patch(path, json={"expected_revision": 1, "tracking_kind": "duration"}).status_code
        == 403
    )
    with role_session(db, "studio_web", actor) as session:
        for table in ("exercises", "exercise_translations", "exercise_categories", "categories"):
            assert session.scalar(text(f"SELECT count(*) FROM studio.{table}")) == 0
        assert session.execute(text("UPDATE studio.exercises SET row_version=2")).rowcount == 0
    with pytest.raises(ProgrammingError), role_session(db, "studio_web", actor) as session:
        session.execute(
            text(
                "INSERT INTO studio.exercises (created_by_user_id,draft_tracking_kind) VALUES (:id,'reps')"
            ),
            {"id": actor},
        )


def test_other_coach_cannot_read_or_rewrite_draft(coach):
    client, db, _, _ = coach
    draft = create(client)
    with db.begin() as conn:
        roles.grant_coach(conn, storage.AUTH, actor="operator")
    try:
        with role_session(db, "studio_web", storage.USER) as session:
            assert (
                session.scalar(
                    text("SELECT count(*) FROM studio.exercise_translations WHERE exercise_id=:id"),
                    {"id": draft["id"]},
                )
                == 0
            )
            assert (
                session.execute(
                    text("UPDATE studio.exercises SET row_version=2 WHERE id=:id"),
                    {"id": draft["id"]},
                ).rowcount
                == 0
            )
    finally:
        with db.begin() as conn:
            roles.revoke_coach(conn, storage.AUTH, actor="operator")


def test_translations_unique(coach):
    client, db, _, _ = coach
    for changes in (
        {"locale": "uk"},
        {"locale": "de"},
        {"title": "   "},
        {"instructions": ""},
        {"title": "x" * 241},
    ):
        body = deepcopy(DRAFT)
        body["translations"][1].update(changes)
        assert client.post(URL, json=body).status_code == 422
    for changes in ({"tracking_kind": "other"}, {"translations": DRAFT["translations"][:1]}):
        assert client.post(URL, json={**DRAFT, **changes}).status_code == 422
    draft = create(client)
    with pytest.raises(IntegrityError), db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO studio.exercise_translations (exercise_id,locale,title,instructions) VALUES (:id,'uk','A','B')"
            ),
            {"id": draft["id"]},
        )


def test_optimistic_edit(coach):
    client, _, _, _ = coach
    path = f"{URL}/{create(client)['id']}"
    barrier = Barrier(2)

    def change(kind):
        barrier.wait(timeout=10)
        return client.patch(path, json={"expected_revision": 1, "tracking_kind": kind})

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(change, ["duration", "reps_load"]))
    assert sorted(r.status_code for r in results) == [200, 409]
    current = client.get(path).json()
    assert current == next(r.json() for r in results if r.status_code == 200)
    assert current["revision"] == 2
    assert (
        client.patch(
            path, json={"expected_revision": 1, "translations": DRAFT["translations"]}
        ).status_code
        == 409
    )
    assert client.get(path).json() == current
    updated = deepcopy(DRAFT["translations"])
    updated[1]["instructions"] = "Use a stable support."
    result = client.patch(path, json={"expected_revision": 2, "translations": updated})
    assert result.status_code == 200
    assert result.json()["revision"] == 3
    assert {t["locale"]: t["instructions"] for t in result.json()["translations"]}[
        "en"
    ] == "Use a stable support."


def test_local_category_links_atomic(coach):
    client, db, _, _ = coach
    with db.begin() as conn:
        for _ in range(2):
            conn.execute(
                text("""
INSERT INTO studio.categories (code,names,sort_order)
VALUES ('test-balance',jsonb_build_object('uk','Тест','en','Test'),1)
ON CONFLICT (code) DO NOTHING
""")
            )
    draft = create(client, {**DRAFT, "category_codes": ["test-balance"]})
    path = f"{URL}/{draft['id']}"
    assert draft["category_codes"] == ["test-balance"]
    result = client.patch(
        path,
        json={"expected_revision": 1, "category_codes": ["unknown"], "tracking_kind": "duration"},
    )
    assert result.status_code == 422
    assert client.get(path).json() == draft
    result = client.patch(path, json={"expected_revision": 1, "category_codes": []})
    assert result.status_code == 200 and result.json()["category_codes"] == []


def test_studio_exercises_round_trip_as_unpublished_drafts(coach):
    client, _, _, _ = coach
    source = Path(__file__).resolve().parents[4] / "docs/content/exercises.csv"
    ids = set()
    with source.open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream, delimiter="|"):
            body = {
                "tracking_kind": record["tracking"],
                "translations": [
                    {
                        "locale": lang,
                        "title": record["name_" + lang],
                        "instructions": record["cue_" + lang],
                    }
                    for lang in ("uk", "en")
                ],
            }
            draft = create(client, body)
            ids.add(draft["id"])
            saved = client.get(f"{URL}/{draft['id']}").json()
            assert saved["tracking_kind"] == body["tracking_kind"]
            assert {item["locale"]: item["instructions"] for item in saved["translations"]} == {
                lang: record["cue_" + lang] for lang in ("uk", "en")
            }
    assert len(ids) >= 23


def test_patch_preserves_omitted_cues_and_clears_explicit_null(coach):
    client, _, _, _ = coach
    body = deepcopy(DRAFT)
    body["translations"][0]["coaching_cues"] = "Зберігайте опору."
    body["translations"][1]["coaching_cues"] = "Keep your support."
    path = f"{URL}/{create(client, body)['id']}"
    updated = deepcopy(DRAFT["translations"])
    updated[0]["title"] = "Підйом"
    updated[1]["coaching_cues"] = None
    response = client.patch(path, json={"expected_revision": 1, "translations": updated})
    assert response.status_code == 200
    assert {t["locale"]: t["coaching_cues"] for t in client.get(path).json()["translations"]} == {
        "uk": "Зберігайте опору.",
        "en": None,
    }


def test_coach_editor_pages_require_role_and_ownership(coach):
    client, db, _, auth_id = coach
    draft = create(client)
    paths = ["/coach/exercises", f"/coach/exercises/{draft['id']}/edit"]
    for path in paths:
        page = client.get(path)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
        assert "data-exercise-editor" in page.text
    assert client.get(f"/coach/exercises/{uuid4()}/edit").status_code == 404
    with db.begin() as conn:
        roles.revoke_coach(conn, auth_id, actor="operator")
    for path in paths:
        assert client.get(path).status_code == 403


def test_editor_lost_create_reply_and_demo_roundtrip(coach):
    client, db, actor, _ = coach
    key = uuid4().hex
    headers = {"Idempotency-Key": key}
    data = {**DRAFT, "demo_url": "https://youtu.be/ABCDEFGHIJK"}
    first = client.post(URL, json=data, headers=headers)
    assert first.status_code == 201
    again = client.post(URL, json=data, headers=headers)
    assert first.json() == again.json()
    draft = first.json()
    assert draft["demo_url"] == data["demo_url"] and draft["published_version"] is None
    with db.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM studio.exercises WHERE created_by_user_id=:id"),
                {"id": actor},
            )
            == 1
        )
    assert client.post(URL, json=DRAFT, headers=headers).status_code == 409
    path = f"{URL}/{draft['id']}"
    assert client.get(path).json() == draft
    for bad in (
        "javascript:alert(1)",
        "https://youtube.com.evil.invalid/watch?v=ABCDEFGHIJK",
        "https://youtu.be/ABCDEFGHIJK?token=test",
    ):
        assert client.patch(path, json={"expected_revision": 1, "demo_url": bad}).status_code == 422
    cleared = client.patch(path, json={"expected_revision": 1, "demo_url": None})
    assert cleared.status_code == 200 and cleared.json()["demo_url"] is None
    published = client.post(
        path + "/publish", json={"expected_revision": 2}, headers={"Idempotency-Key": uuid4().hex}
    )
    assert published.status_code == 201
    assert client.get(path).json()["published_version"] == 1


def test_repeated_create_uses_original_resource(coach):
    client, _, _, _ = coach
    headers = {"Idempotency-Key": uuid4().hex}
    first = client.post(URL, json=DRAFT, headers=headers)
    second = client.post(URL, json=DRAFT, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
