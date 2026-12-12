# S16-10 — Обмежити ресурси HTTP-запитів перед дорогими операціями

**Одна задача:** Закрити відтворені slow-body та timezone CPU amplification; перевірити bounded admission на 1000 паралельних запитах.

Залежить від S03-09, S04-06. Gates: немає для локальної роботи. Тип security.
Початковий статус todo; фактичний — `.workflow/state.json`.

## Контекст і межі

`docs/security-capacity-2026-12-12.md`. Локальні synthetic probes; не live DDoS/load. 1000 ASGI requests probe не доводить production throughput. Чинний request ID/error/no-store/CSRF/body byte cap збережено. DB transactions не перериваються загальним request timeout. Без міграцій, зовнішніх provider calls чи deploy.

## Файли відповідальності

- `server/studio/shared/security.py`
- `server/studio/shared/errors.py`
- `server/studio/main.py`
- `server/studio/accounts/routes.py`
- `server/tests/security/auth/test_request_resources.py`

Документація аудиту, реєстрація картки, CURRENT/state/evidence — integrator.

## Acceptance

| Сценарій | Результат |
|---|---|
| bounded_admission | 1000 одночасних slow-body запитів допускають не більше 64 активних на ASGI app/process, решта отримує 503+Retry-After без читання body; health/live лишається доступним. |
| total_body_deadline | Повністю відсутній або повільно надсиланий JSON отримує 408 за загальним бюджетом, не новим timeout на кожен chunk; байтовий cap64KB лишається. |
| slot_lifecycle | Звичайне завершення, exception, disconnect та cancellation звільняють слот; немає черги очікування admission чи подвійної відповіді. |
| cheap_timezone | Allowlist часових поясів будується один раз; повторні дозволені/невідомі значення не сканують filesystem; невідомі значення лишаються422. |
| preserve_boundary | Оригінальний safe error envelope, request ID, security headers, Origin/CSRF та auth/account checks не послаблено. |

## Доставка

Executable RED → мінімальний fix → GREEN, affected security/contract suites, read-only review. Жодних секретів у probes чи логах. Перевірити diff; один GREEN commit і дозволений push у task/execution-v4.

```sh
.venv/bin/python -m pytest server/tests/security/auth/test_request_resources.py -q
```

```text
fix(security): [S16-10] bound request resource usage
```

Evidence: `.workflow/evidence/S16-10.json`. Після — продовжити дозволений аудит поточного auth/billing/DB, окремі дефекти оформлювати окремими картками.
