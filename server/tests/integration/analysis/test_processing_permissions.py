"""Owner-scoped permissions are independent of purchases and never implied."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from studio.shared.authorization import AccessDenied
from studio.shared.context import Actor

from server.tests.integration.database import test_auth_storage as storage
from server.tests.support.actors import role_session

database_engine = storage.database_engine
storage_db = storage.storage_db
actor = Actor(storage.USER)


@pytest.fixture()
def permissions():
    from studio.media import permissions

    return permissions


def test_no_default_consent(storage_db, permissions):
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        for purpose in ("personalization", "model_training"):
            with pytest.raises(AccessDenied):
                permissions.require_permission(
                    s, actor, purpose=purpose, policy_version="never-approved"
                )
        for version in ["", "  ", "version\n1", "x" * 129]:
            with pytest.raises(ValueError):
                permissions.grant(
                    s, actor, decision_id=uuid4(), purpose="personalization", policy_version=version
                )
        with pytest.raises(ValueError):
            permissions.grant(
                s, actor, decision_id=uuid4(), purpose="unspecified", policy_version="v1"
            )


def test_purposes_separate(storage_db, permissions):
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        grant = permissions.grant(
            s, actor, decision_id=uuid4(), purpose="personalization", policy_version="v1"
        )
        assert (
            permissions.require_permission(s, actor, purpose="personalization", policy_version="v1")
            == grant
        )
        for purpose, version in [("model_training", "v1"), ("personalization", "v2")]:
            with pytest.raises(AccessDenied):
                permissions.require_permission(s, actor, purpose=purpose, policy_version=version)
        model = permissions.grant(
            s, actor, decision_id=uuid4(), purpose="model_training", policy_version="v1"
        )
        permissions.revoke(s, actor, grant)
        assert (
            permissions.require_permission(s, actor, purpose="model_training", policy_version="v1")
            == model
        )
        permissions.revoke(s, actor, model)


def test_revocation_effective(storage_db, permissions):
    opts = {"purpose": "personalization", "policy_version": "v2"}
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        old = permissions.grant(s, actor, decision_id=uuid4(), **opts)
    with role_session(storage_db, "studio_web", actor.user_id) as job:
        assert permissions.require_permission(job, actor, **opts) == old
        with role_session(storage_db, "studio_web", actor.user_id) as owner:
            permissions.revoke(owner, actor, old)
        with pytest.raises(AccessDenied):
            permissions.require_permission(job, actor, **opts)
        renewed = permissions.grant(job, actor, decision_id=uuid4(), **opts)
        assert renewed != old
        with pytest.raises(AccessDenied):
            permissions.require_permission(job, actor, **opts, grant_id=old)
        assert permissions.require_permission(job, actor, **opts, grant_id=renewed) == renewed
        permissions.revoke(job, actor, renewed)
        assert (
            job.scalar(
                text("""SELECT count(*) FROM studio.processing_permissions
            WHERE id IN (:id,:new) AND revoked_at >= granted_at AND status='revoked'"""),
                {"id": old, "new": renewed},
            )
            == 2
        )


def test_private_notes_opt_in(storage_db, permissions):
    opts = {"purpose": "personalization", "policy_version": "v3"}
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        first = permissions.grant(s, actor, decision_id=uuid4(), **opts)
        with pytest.raises(AccessDenied):
            permissions.require_private_note(
                s,
                actor,
                policy_version="v3",
                grant_id=first,
                note_owner=actor.user_id,
                coach_authorized=True,
            )
        permissions.revoke(s, actor, first)
        with pytest.raises(ValueError):
            permissions.grant(
                s,
                actor,
                decision_id=uuid4(),
                purpose="model_training",
                policy_version="v3",
                private_notes=True,
            )
        current = permissions.grant(s, actor, decision_id=uuid4(), **opts, private_notes=True)
        for owner, approved in [(actor.user_id, False), (uuid4(), True)]:
            with pytest.raises(AccessDenied):
                permissions.require_private_note(
                    s,
                    actor,
                    policy_version="v3",
                    grant_id=current,
                    note_owner=owner,
                    coach_authorized=approved,
                )
        assert (
            permissions.require_private_note(
                s,
                actor,
                policy_version="v3",
                grant_id=current,
                note_owner=actor.user_id,
                coach_authorized=True,
            )
            == current
        )
        permissions.revoke(s, actor, current)


def test_no_forging_or_reviving(storage_db, permissions):
    opts = {"purpose": "personalization", "policy_version": "v4"}
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        gid = permissions.grant(s, actor, decision_id=uuid4(), **opts)
    with role_session(storage_db, "studio_web", uuid4()) as other:
        assert other.scalar(text("SELECT count(*) FROM studio.processing_permissions")) == 0
        with pytest.raises(AccessDenied):
            permissions.require_permission(other, actor, **opts)
        with pytest.raises(AccessDenied):
            permissions.revoke(other, actor, gid)
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        permissions.revoke(s, actor, gid)
        assert (
            s.execute(
                text("UPDATE studio.processing_permissions SET status='granted' WHERE id=:id"),
                {"id": gid},
            ).rowcount
            == 0
        )
    for sql in [
        "DELETE FROM studio.processing_permissions",
        "UPDATE studio.processing_permissions SET private_notes=true",
        "UPDATE studio.processing_permissions SET granted_at=now()",
        "INSERT INTO studio.processing_permissions(user_id,purpose,policy_version,granted_at) VALUES(:u,'personalization','v4',now())",
        "INSERT INTO studio.processing_permissions(user_id,purpose,policy_version) VALUES(:u,'personalization','v4')",
    ]:
        with (
            pytest.raises(DBAPIError) as error,
            role_session(storage_db, "studio_web", actor.user_id) as s,
        ):
            s.execute(text(sql), {"u": uuid4()})
        assert error.value.orig.sqlstate == "42501"


def test_concurrent_grant(storage_db, permissions):
    opts = {"decision_id": uuid4(), "purpose": "personalization", "policy_version": "v5"}
    barrier = Barrier(2, timeout=10)

    def grant(_):
        with role_session(storage_db, "studio_web", actor.user_id) as s:
            barrier.wait()
            return permissions.grant(s, actor, **opts)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(grant, range(2))
    assert a == b
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        with pytest.raises(AccessDenied):
            permissions.grant(s, actor, **{**opts, "policy_version": "new-policy"})
        permissions.revoke(s, actor, a)


def test_permission_storage_is_private(storage_db):
    with storage_db.connect() as conn:
        assert (
            conn.scalar(
                text("""SELECT relrowsecurity FROM pg_class
                WHERE oid=to_regclass('studio.processing_permissions')""")
            )
            is True
        )
        for role in ("anon", "authenticated", "studio_auth_runtime", "studio_worker"):
            assert not conn.scalar(
                text("""SELECT has_any_column_privilege(:role,
                'studio.processing_permissions','SELECT,INSERT,UPDATE')"""),
                {"role": role},
            )
    with role_session(storage_db, "studio_web", actor.user_id) as s:
        assert (
            s.scalar(
                text("SELECT count(*) FROM studio.processing_permissions WHERE status='granted'")
            )
            == 0
        )


def test_replaying_old_decision_cannot_restore_notes(storage_db, permissions):
    opts = {
        "decision_id": uuid4(),
        "purpose": "personalization",
        "policy_version": "v6",
        "private_notes": True,
    }
    with role_session(storage_db, "studio_web", actor.user_id) as owner:
        grant_id = permissions.grant(owner, actor, **opts)
        permissions.revoke(owner, actor, grant_id)
    with (
        role_session(storage_db, "studio_web", actor.user_id) as retry,
        pytest.raises(AccessDenied),
    ):
        permissions.grant(retry, actor, **opts)
