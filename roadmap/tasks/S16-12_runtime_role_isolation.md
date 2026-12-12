# S16-12 — Відхиляти змішані та owner runtime roles

Fail closed для web/auth/worker підключень із чужою runtime membership або ownership таблиць.

Depends: S16-11. Локальна робота дозволена власником 2026-12-12.

## Межі

Configuration hardening для підтвердженого R6; не називати unauthenticated HTTP exploit. Без migration чи changes to expected application grants. PostgreSQL transactions/actual RLS, не mock. No UI source changes.

## Файли

- `server/studio/db.py`
- `server/studio/auth/runtime.py`
- `server/studio/billing/runtime.py`
- `server/tests/security/database/test_runtime_roles.py`

## Acceptance

- **mixed_roles**: Web+worker, auth+worker/web і всі інші mixed runtime combinations відхиляються; чисті narrow roles працюють.
- **table_owner**: Роль web/worker, що володіє лише таблицею, а не schema, відхиляється; реальний RLS bypass до fix відтворено.
- **no_persistent_privilege**: Тест створює тільки транзакційні NOLOGIN roles у isolated test DB; rollback прибирає grants/ownership/roles, production не чіпає.

## Доставка

RED → GREEN, affected regression, read-only review, evidence/CURRENT/state.

```sh
DOCKER_HOST=unix://$HOME/.colima/studio-s01/docker.sock .venv/bin/python -m tools.local_stack test .venv/bin/python -m pytest server/tests/security/database/test_runtime_roles.py -q --tb=short
```

```text
fix(security): [S16-12] reject elevated runtime roles
```
