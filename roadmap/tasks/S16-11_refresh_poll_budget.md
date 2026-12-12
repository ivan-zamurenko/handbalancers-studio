# S16-11 — Обмежити DB polling під час refresh

Зменшити amplification очікувачів refresh зі збереженням DB lease/fencing, deadline й local revocation.

Depends: S16-10. Локальна робота дозволена власником 2026-12-12.

## Межі

Тільки auth refresh. Isolated PostgreSQL + локальний Supabase, без hosted provider/load. Exponential backoff із bounded jitter; загальний WAIT budget лишається6с. Без in-memory session truth, нових integrations чи DB schema changes. DOCKER_HOST явний Colima studio-s01.

## Файли

- `server/studio/auth/refresh.py`
- `server/tests/integration/auth/test_refresh_session.py`

## Acceptance

- **bounded_polling**: Кілька реальних DB waiters за 6 с виконують не більше 14 read/claim transactions кожен; provider не викликається до отримання lease.
- **safety**: Parallel rotation, transient retry, logout, stale fencing, cancellation і real-local-Supabase refresh не регресують.

## Доставка

RED → GREEN, affected regression, read-only review, evidence/CURRENT/state.

```sh
PATH="$PWD/.local-tools/supabase-cli/node_modules/@supabase/cli-darwin-arm64/bin:$PATH" DOCKER_HOST=unix://$HOME/.colima/studio-s01/docker.sock .venv/bin/python -m tools.local_stack test .venv/bin/python -m pytest server/tests/integration/auth/test_refresh_session.py -q --tb=short
```

```text
fix(auth): [S16-11] bound refresh database polling
```
