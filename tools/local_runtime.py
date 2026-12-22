"""Bootstrap only the two local Supabase profiles. Never accept a URL or log secrets."""

import argparse
import base64
import json
import os
import re
import secrets
import stat
from pathlib import Path
from typing import NoReturn
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from studio.auth.runtime import check_auth_role
from studio.billing.runtime import _WORKER_CHECK
from studio.db import web_transaction_for
from studio.settings import Settings
from studio.shared.context import Actor

from tools import check_migrations as checks
from tools import local_stack
from tools.local_stack import ROOT, UnsafeDatabaseTarget

GROUPS = {"web": "studio_web", "auth": "studio_auth_runtime", "worker": "studio_worker"}
KEYS = (*GROUPS, "encryption")
PORTS = {"dev": 54322, "test": 55322}


def ensure(ok: bool, message: str) -> None:
    if not ok:
        raise UnsafeDatabaseTarget(message)


def target(profile: str) -> tuple[Path, dict]:
    ensure(
        profile in PORTS and not any(k.startswith("PG") for k in os.environ),
        "Invalid local profile or environment",
    )
    folder = ROOT / ".local-tools/supabase" / profile
    ensure(folder.resolve() == folder and folder.is_dir(), "Missing private local profile")
    return folder, local_stack.verify_container(profile)


def create_private(path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({key: secrets.token_hex(32) for key in KEYS}, stream)


def read_migration_password(directory: Path) -> str:
    return read_private(directory / "migration_credentials.json", keys=("password",))["password"]


def read_private(path: Path, *, keys: tuple[str, ...] = KEYS) -> dict[str, str]:
    try:
        info = path.lstat()
        ensure(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= 1024,
            "Unsafe credentials file",
        )
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW)) as stream:
            ensure(os.path.samestat(info, os.fstat(stream.fileno())), "Local file changed")
            data = json.load(stream)
        ensure(
            isinstance(data, dict)
            and set(data) == set(keys)
            and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in data.values())
            and len(set(data.values())) == len(keys),
            "Invalid local credentials",
        )
        return data
    except (OSError, ValueError, TypeError):
        raise UnsafeDatabaseTarget("Cannot read private local configuration") from None


def _url(profile: str, name: str, password: str) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=name,
        password=password,
        host="127.0.0.1",
        port=PORTS[profile],
        database="postgres",
    )


def _engine(url: URL):
    return create_engine(
        url,
        hide_parameters=True,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        connect_args={
            "connect_timeout": 5,
            "options": "-c default_transaction_read_only=on -c statement_timeout=10000",
        },
    )


def _schema(c) -> str:
    head = checks.single_head(ROOT / "server/alembic")
    ensure(
        c.execute(text("SELECT version_num FROM studio.alembic_version")).scalar_one() == head,
        "Stale migration",
    )
    context = checks.MigrationContext.configure(
        c,
        opts={
            "include_schemas": True,
            "include_name": checks.include_migration_name,
            "version_table_schema": "studio",
            "compare_server_default": True,
        },
    )
    ensure(
        not checks.compare_metadata(context, checks.Base.metadata),
        "Local schema differs from models",
    )
    checks.verify_isolation(c)
    return head


def _check_login(s: Session, name: str, group: str) -> None:
    row = s.execute(
        text("""
SELECT session_user=current_user AND current_user=:name AND rolcanlogin AND rolinherit
 AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
 AND pg_has_role(current_user,:group,'USAGE')
 AND (SELECT count(*) FROM pg_auth_members m WHERE m.member=r.oid)=1
 AND NOT EXISTS (SELECT FROM pg_auth_members m WHERE m.member=r.oid AND m.admin_option)
 AND NOT EXISTS (SELECT FROM pg_roles p WHERE p.rolname NOT IN (:name,:group)
                 AND pg_has_role(current_user,p.oid,'MEMBER'))
FROM pg_roles r WHERE rolname=current_user
"""),
        {"name": name, "group": group},
    ).scalar_one()
    ensure(row is True, "Expected exactly one non-admin service role")


def _check_service(profile: str, key: str, password: str) -> None:
    name = f"studio_{profile}_{key}"
    engine = _engine(_url(profile, name, password))
    try:
        if key == "web":
            for _ in range(2):
                actor = Actor(uuid4())
                with web_transaction_for(engine)(actor) as web:
                    _check_login(web, name, GROUPS[key])
                    ensure(
                        web.scalar(text("SELECT current_setting('studio.user_id')"))
                        == str(actor.user_id),
                        "Actor mismatch",
                    )
                    ensure(
                        not web.scalar(text("SELECT EXISTS (SELECT FROM studio.users)")),
                        "Actor isolation failed",
                    )
                with engine.connect() as c:
                    ensure(
                        not c.scalar(text("SELECT current_setting('studio.user_id',true)")),
                        "Actor leaked across requests",
                    )
        else:
            with Session(engine) as session, session.begin():
                _check_login(session, name, GROUPS[key])
                if key == "auth":
                    check_auth_role(session)
                    session.execute(text("SELECT id FROM studio_private.web_sessions LIMIT 0"))
                else:
                    ensure(session.scalar(_WORKER_CHECK) is True, "Worker guard failed")
                    session.execute(text("SELECT user_id FROM studio.subscriptions LIMIT 0"))
    finally:
        engine.dispose()


def check(profile: str, *, provision: bool = False) -> str:
    directory, container = target(profile)
    path = directory / "runtime.json"
    engine = _engine(_url(profile, "migration_owner", read_migration_password(directory)))
    try:
        with engine.begin() as c:
            c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            head = _schema(c)
            names = [f"studio_{profile}_{key}" for key in GROUPS]
            existing = c.scalar(
                text("SELECT count(*) FROM pg_roles WHERE rolname::text=ANY(:names)"),
                {"names": names},
            )
            ensure(existing in (0, len(names)), "Incomplete login group")
            if provision and not existing:
                if not path.exists():
                    create_private(path)
                credentials = read_private(path)
                sql = ["BEGIN", "SET LOCAL lock_timeout='3s'", "SET LOCAL statement_timeout='5s'"]
                for key, group in GROUPS.items():
                    name = f"studio_{profile}_{key}"
                    # Only libpq's SCRAM verifier crosses the local admin channel.
                    verifier = c.connection.driver_connection.pgconn.encrypt_password(
                        credentials[key].encode(), name.encode(), b"scram-sha-256"
                    ).decode()
                    ensure(
                        verifier.startswith("SCRAM-SHA-256$") and "'" not in verifier,
                        "Invalid verifier",
                    )
                    sql.append(f"""CREATE ROLE {name} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
                        INHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{verifier}' IN ROLE {group}""")
                    sql.append(f"GRANT CONNECT ON DATABASE postgres TO {name}")
                # Reject unexpected transitive memberships before any login persists.
                sql.append("""DO $guard$ BEGIN
                    IF EXISTS (SELECT FROM pg_auth_members m
                        JOIN pg_roles g ON g.oid=m.member
                        WHERE g.rolname IN ('studio_web','studio_auth_runtime','studio_worker')
                    ) THEN RAISE EXCEPTION 'Unexpected service membership'; END IF;
                END $guard$""")
                sql.append("COMMIT")
                local_stack.execute_local_sql(container, ";\n".join(sql) + ";")
    finally:
        engine.dispose()
    secrets_by_role = read_private(path)
    for service in GROUPS:
        _check_service(profile, service, secrets_by_role[service])
    return head


def application(profile: str):
    """Build the normal app with local mail and the three scoped connections only."""
    from studio.main import create_app

    directory, _ = target(profile)
    private = read_private(directory / "runtime.json")
    status = json.loads(
        local_stack.cli_output(
            ["status", "--output", "json"], directory, local_stack.docker_environment()
        )
    )
    origin = "http://127.0.0.1:8000" if profile == "dev" else "http://127.0.0.1:8765"
    provider = "http://127.0.0.1:" + str(PORTS[profile] - 1)
    ensure(status["API_URL"] == provider, "Unexpected local auth endpoint")

    def url(key: str):
        return _url(profile, f"studio_{profile}_{key}", private[key]).render_as_string(
            hide_password=False
        )

    return create_app(
        Settings.model_validate(
            {
                "app_env": f"local-{profile}",
                "public_origin": origin,
                "database_url": url("web"),
                "auth_database_url": url("auth"),
                "worker_database_url": url("worker"),
                "auth_email_enabled": True,
                "supabase_url": provider,
                "supabase_publishable_key": status["ANON_KEY"],
                "token_encryption_key": base64.b64encode(
                    bytes.fromhex(private["encryption"])
                ).decode(),
            }
        )
    )


def smoke(profile: str) -> None:
    ensure(profile == "test", "Synthetic registration is limited to the local test profile")
    from fastapi.testclient import TestClient

    from server.tests.integration.auth.test_verify_email import code_for

    check(profile)
    app = application(profile)
    origin = app.state.settings.public_origin
    email = f"local-{uuid4().hex}@example.test"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        registered = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": secrets.token_urlsafe(24),
                "first_name": "Іван",
                "last_name": "Тестовий",
            },
        )
        ensure(registered.status_code == 202, "Registration failed")
        result = client.post(
            "/api/auth/verify-email", json={"email": email, "token": code_for(email)}
        )
        ensure(result.status_code == 200, "Verification failed")
        session = client.get("/api/session").json()
        ensure(session.get("authenticated") is True, "No authenticated session")
        profile_read = client.get("/api/me/profile")
        ensure(
            profile_read.status_code == 200 and profile_read.json()["id"] == session["user"]["id"],
            "Profile mismatch",
        )
        logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": session["csrf_token"]})
        ensure(
            logout.status_code == 204 and client.get("/api/me/profile").status_code == 401,
            "Logout failed",
        )


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, "Invalid local command. Use --help for supported actions.\n")


def main() -> int:
    cli = _Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("action", choices=("provision", "verify", "smoke", "serve"))
    cli.add_argument("profile", choices=PORTS)
    args = cli.parse_args()
    try:
        if args.action == "smoke":
            smoke(args.profile)
            print("Local test registration, verification, session, profile and logout passed")
        else:
            head = check(args.profile, provision=args.action == "provision")
            print(f"Local {args.profile} {head} schema and isolated service logins verified")
            if args.action == "serve":
                ensure(args.profile == "dev", "Only serve the local development profile")
                import uvicorn

                uvicorn.run(application("dev"), host="127.0.0.1", port=8000, access_log=False)
        return 0
    except UnsafeDatabaseTarget as error:
        print(str(error))
    except Exception as error:  # noqa: BLE001 - CLI boundary must never echo connection errors
        print(f"Local check failed ({type(error).__name__}), details withheld")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
