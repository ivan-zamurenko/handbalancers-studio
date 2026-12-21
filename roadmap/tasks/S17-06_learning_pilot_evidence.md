# S17-06 — Перевірити повторну користь у дослідницькій групі

**Одна задача:** Чотиритижневий дозволений пілот 10–15 людей: практика, зрозумілість nextstep, review SLA, час тренера та висновок про пропозицію.

| Поле | Значення |
|---|---|
| Залежить від | S02-08, S06-08, S11-13, S10-13, S10-14, S13-07, S16-09, S17-01, S17-02, S16-07, S16-14 |
| Gates | G_PRIVACY, G_VIDEO, G_METHOD, G_RULES, G_PRODUCTION |
| Тип перевірки | gate |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `docs/research/studio-pilot-findings.md`
- `tools/check_pilot_readiness.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `delivery_ready` | Усі actual readiness checks обраного способу доставки пройдені; немає waiver прихованих prerequisites. |
| `actual_cohort` | Реальні добровільні учасники/consent, фактичні тижні й denominator; жодного invented outcome. |
| `capacity_value` | Повернення/наступна дія/час тренера/SLA виміряні; інтерес, покупка й поновлення розділені. |
| `scope_honest` | Research формат не урізаний Pro; оплата/deploy/outreach лише за конкретним дозволом; gates не autoapprove. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Консервативні поточні release dependencies лишаються до конкретного результату S16-09. Без дозволу/учасників env_blocked; жодного маркетингового надсилання цим планом.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/check_pilot_readiness.py --cohort
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(product): [S17-06] learning pilot evidence
```

Evidence: `.workflow/evidence/S17-06.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
