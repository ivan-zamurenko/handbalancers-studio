# S16-13 — Обмежити повторні виклики платіжного провайдера

Атомарні квоти portal/checkout перед мережею; довготривалий claim у БД
з перевіркою token і строку дії під час завершення Checkout.

Залежності: S16-12, S13-02. Локальна робота дозволена власником 2026-12-12.
Контракт аудиту: `docs/security-capacity-2026-12-12.md`.

## Межі

Isolated PostgreSQL та synthetic provider fake. Без Stripe calls, charge,
deploy або змін старої/production БД. Existing customer/attempt tables
отримують quota/lease fields; нова черга не потрібна. Чинний UI вже показує
creating; UI source не змінюється. Нові відмови429 описані нижче;
idempotency, expiry, ownership і entitlement не послаблюються.

## Файли

- `server/alembic/versions/0017_billing_provider_budgets.py`
- `server/studio/billing/models.py`
- `server/studio/billing/checkout.py`
- `server/studio/billing/portal.py`
- `server/studio/billing/routes.py`
- `server/tests/integration/database/test_migration_baseline.py`
- `server/tests/integration/onboarding/test_entitlement_projection.py`
- `server/tests/integration/billing/test_billing_portal.py`
- `server/tests/integration/billing/test_checkout_attempts.py`

Документація аудиту, index/CURRENT/state/evidence — integrator.

## Acceptance

- **Portal budget:** максимум3 provider starts/min/customer, атомарно між
  workers. Четвертий запит429 з Retry-After60. Provider failure витрачає
  вже закомічену квоту; інший користувач має незалежний budget.
- **Checkout claim:** максимум5 provider chains/min/attempt. Паралельний
  same-key caller бачить existing creating без зайвого network call.
  Replay open/completed не витрачає квоту; інший key лишається409.
- **Fencing:** token lease60s, crash recovery з тим самим Stripe key.
  Застарілий/прострочений worker не завершує attempt і не стирає successor
  token; terminal state після webhook не повертається в open.
- **Transactions/grants:** жодного DB lock під час мережі; quota комітиться
  до виклику. Лише необхідні column grants. Additive0017 після actual0016;
  repeat upgrade, model no-drift, RLS/grants і history invariants збережені.

## Доставка

Executable RED → GREEN, affected regression, read-only review, evidence,
CURRENT/state, один green commit та push у task/execution-v4.

```sh
DOCKER_HOST=unix://$HOME/.colima/studio-s01/docker.sock .venv/bin/python -m tools.local_stack test .venv/bin/python -m pytest server/tests/integration/billing -q --tb=short
```

```text
fix(billing): [S16-13] bound provider calls and fence checkout
```
