"""Management is a current decision. Checkout intent and old decisions confer no rights."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from studio.billing import entitlements
from studio.media.permissions import grant, revoke
from studio.shared.authorization import AccessDenied, ResourceHidden
from studio.shared.context import Actor

from server.tests.integration.billing import test_subscription_projection as billing
from server.tests.integration.onboarding import test_coach_access as links
from server.tests.support.actors import role_session

database_engine = billing.database_engine
storage_db = billing.storage_db
sync = billing.sync
flow = links.flow
device = links.device
coach = links.coach
OWNER = Actor(billing.USER)
READY = frozenset({"training_write", "ai_guidance", "weekly_human_review"})


def activate(sync):
    worker, _, db, enqueue = sync
    enqueue()
    assert worker.run_once()
    return db


def change(db, plan):
    with db.begin() as writer:
        writer.execute(
            text("""UPDATE studio.subscriptions SET plan_code=:p,row_version=row_version+1
                       WHERE user_id=:u"""),
            {"p": plan, "u": OWNER.user_id},
        )


def test_expiry_history_retained(sync):
    db = activate(sync)
    with db.begin() as writer:
        writer.execute(
            text("UPDATE studio.subscriptions SET current_period_end=now()-interval '10 seconds'")
        )
    with role_session(db, "studio_web", OWNER.user_id) as web:
        assert hasattr(entitlements.Entitlements, "can_read_own_published_feedback"), (
            "Missing history/feedback distinction"
        )
        from studio.billing.lifecycle import current_access

        access = current_access(web, OWNER, ready=READY)
        assert access.mode is None and not access.rights.capabilities
        assert access.rights.can_read_own_profile and access.rights.can_read_own_history
        assert access.rights.can_read_own_published_feedback
        assert not hasattr(access.rights, "private_notes")
        assert (
            web.scalar(text("SELECT count(*) FROM studio.users WHERE id=:u"), {"u": OWNER.user_id})
            == 1
        )


def test_pro_to_essential_control(sync):
    from studio.billing.lifecycle import current_access

    db = activate(sync)
    change(db, "pro")
    with role_session(db, "studio_web", OWNER.user_id) as web:
        assert current_access(web, OWNER, ready=READY).mode == "coach"
        with db.begin() as writer:
            writer.execute(text("UPDATE studio.checkout_attempts SET plan_code='essential'"))
        assert current_access(web, OWNER, ready=READY).mode == "coach"
        assert current_access(web, OWNER, ready=frozenset({"training_write"})).mode is None
        change(db, "essential")
        now = current_access(web, OWNER, ready=READY)
        assert now.mode == "self" and now.subscription_revision == 3
        assert not ({"ai_guidance", "weekly_human_review"} & now.rights.capabilities)
        with pytest.raises(ResourceHidden):
            current_access(web, Actor(uuid4()), ready=READY)


@pytest.mark.parametrize(
    "event",
    ["revoked", "renewed", "downgrade", "upgrade", "revised", "disabled", "wrong_owner", "policy"],
)
def test_ai_proposal_invalidated(sync, event):
    from studio.planning.management import AiProposalContext, require_current_plus

    db = activate(sync)
    with role_session(db, "studio_web", OWNER.user_id) as web:
        consent = grant(
            web, OWNER, purpose="personalization", policy_version="v1", decision_id=uuid4()
        )
        proposal = AiProposalContext(OWNER.user_id, 1, consent, "v1")
        require_current_plus(web, OWNER, proposal, ready=READY, policy_version="v1")
    if event in {"downgrade", "upgrade", "revised"}:
        change(db, {"downgrade": "essential", "upgrade": "pro", "revised": "plus"}[event])
    if event in {"renewed", "revoked"}:
        with role_session(db, "studio_web", OWNER.user_id) as web:
            revoke(web, OWNER, consent)
            if event == "renewed":
                grant(
                    web, OWNER, purpose="personalization", policy_version="v1", decision_id=uuid4()
                )
    if event == "wrong_owner":
        proposal = AiProposalContext(uuid4(), 1, consent, "v1")
    with role_session(db, "studio_web", OWNER.user_id) as web:
        with pytest.raises(AccessDenied):
            require_current_plus(
                web,
                OWNER,
                proposal,
                ready=READY if event != "disabled" else frozenset(),
                policy_version="v2" if event == "policy" else "v1",
            )
        web.execute(
            text("UPDATE studio.processing_permissions SET status='revoked' WHERE status='granted'")
        )


@pytest.mark.parametrize("plan", ["pro", "pro-plus"])
def test_coach_access_policy(sync, coach, plan):
    from studio.planning.management import require_coach_control

    _, db, coach_id, _ = coach
    assert activate(sync) is db
    actor = Actor(coach_id)
    change(db, plan)
    with (
        role_session(db, "studio_web", coach_id) as web,
        role_session(db, "studio_worker") as reader,
    ):
        with pytest.raises(ResourceHidden):
            require_coach_control(web, reader, actor, OWNER.user_id, ready=READY)
        links.grant(db, coach_id)
        assert require_coach_control(web, reader, actor, OWNER.user_id, ready=READY) is None
        change(db, "plus")
        with pytest.raises(AccessDenied):
            require_coach_control(web, reader, actor, OWNER.user_id, ready=READY)
        change(db, plan)
        with db.begin() as writer:
            writer.execute(
                text(
                    "UPDATE studio.coach_member_access SET status='revoked',revoked_at=now() WHERE coach_user_id=:id"
                ),
                {"id": coach_id},
            )
        with pytest.raises(ResourceHidden):
            require_coach_control(web, reader, actor, OWNER.user_id, ready=READY)


def test_period_end_not_immediate_delete(sync):
    from studio.billing.lifecycle import current_access

    worker, provider, db, enqueue = sync
    provider.subscription["cancel_at_period_end"] = True
    activate(sync)
    with role_session(db, "studio_web", OWNER.user_id) as web:
        assert current_access(web, OWNER, ready=READY).mode == "ai"
        assert current_access(web, OWNER).mode is None
        provider.subscription["status"] = "canceled"
        enqueue("evt_ended", "customer.subscription.deleted")
        assert worker.run_once()
        ended = current_access(web, OWNER, ready=READY)
        assert ended.mode is None and ended.rights.can_read_own_history


def test_subscription_and_effective_time_are_read_together(sync):
    """A later clock read could cross a start boundary after cancellation."""
    from sqlalchemy import event
    from studio.billing.lifecycle import current_access

    db = activate(sync)
    observed = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if "FROM studio.subscriptions" in statement:
            observed.append("statement_timestamp()" in statement)

    with role_session(db, "studio_web", OWNER.user_id) as web:
        event.listen(db, "before_cursor_execute", capture)
        try:
            assert current_access(web, OWNER, ready=READY).mode == "ai"
        finally:
            event.remove(db, "before_cursor_execute", capture)
    assert observed == [True]
