"""Reject effective privilege escalation using real, transactional PostgreSQL roles."""

from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from studio.auth.runtime import check_auth_role
from studio.billing.runtime import _WORKER_CHECK
from studio.db import _WEB_ROLE_CHECK

from server.tests.integration.database.test_migration_baseline import (  # noqa: F401
    configuration,
    engine,
    operator_engine,
)


@pytest.fixture(scope="module")
def role_database(operator_engine):  # noqa: F811
    with operator_engine.begin() as connection:
        command.upgrade(configuration(connection), "head")
    # Existing local test-stack operator, never a new persistent privileged login.
    admin = create_engine(
        operator_engine.url.set(username="supabase_admin"),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    try:
        yield admin
    finally:
        admin.dispose()


def accepted(connection, runtime):
    if runtime == "studio_auth_runtime":
        try:
            check_auth_role(connection)
        except ValueError:
            return False
        return True
    return connection.scalar(_WEB_ROLE_CHECK if runtime == "studio_web" else _WORKER_CHECK)


@pytest.mark.parametrize("runtime", ["studio_web", "studio_auth_runtime", "studio_worker"])
@pytest.mark.parametrize("extra", [None, "studio_web", "studio_auth_runtime", "studio_worker"])
def test_runtime_membership_must_be_exclusive(role_database, runtime, extra):
    role = "studio_audit_" + uuid4().hex
    try:
        with role_database.connect() as connection, connection.begin() as transaction:
            connection.execute(text(f"CREATE ROLE {role} NOLOGIN INHERIT NOBYPASSRLS"))
            for membership in {runtime, extra} - {None}:
                connection.execute(text(f"GRANT {membership} TO {role}"))
            connection.execute(text(f"SET LOCAL ROLE {role}"))
            assert accepted(connection, runtime) is (extra is None or extra == runtime)
            transaction.rollback()
    finally:
        with role_database.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT count(*) FROM pg_roles WHERE rolname=:role"), {"role": role}
                )
                == 0
            )


@pytest.mark.parametrize("runtime", ["studio_web", "studio_auth_runtime", "studio_worker"])
def test_runtime_cannot_own_an_individual_product_table(role_database, runtime):
    role = "studio_audit_" + uuid4().hex
    foreign, actor = uuid4(), uuid4()
    table = "studio.users" if runtime == "studio_web" else "studio_private.web_sessions"
    try:
        with role_database.connect() as connection, connection.begin() as transaction:
            connection.execute(text("INSERT INTO auth.users(id) VALUES(:id)"), {"id": foreign})
            connection.execute(
                text(
                    "INSERT INTO studio.users(id,auth_user_id,locale,timezone) "
                    "VALUES(:id,:id,'uk','UTC')"
                ),
                {"id": foreign},
            )
            connection.execute(text(f"CREATE ROLE {role} NOLOGIN INHERIT NOBYPASSRLS"))
            connection.execute(text(f"GRANT {runtime} TO {role}"))
            connection.execute(text(f"ALTER TABLE {table} OWNER TO {role}"))
            connection.execute(text(f"SET LOCAL ROLE {role}"))
            connection.execute(
                text("SELECT set_config('studio.user_id', :actor, true)"), {"actor": str(actor)}
            )
            if runtime == "studio_web":
                # Demonstrate the danger: table ownership alone bypasses row isolation.
                assert connection.scalar(text("SELECT count(*) FROM studio.users")) == 1
                assert connection.execute(text("UPDATE studio.users SET locale='en'")).rowcount == 1
            assert accepted(connection, runtime) is False
            transaction.rollback()
    finally:
        with role_database.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT count(*) FROM pg_roles WHERE rolname=:role"), {"role": role}
                )
                == 0
            )
