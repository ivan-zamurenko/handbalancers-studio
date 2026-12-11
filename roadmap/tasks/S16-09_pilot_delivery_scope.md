# S16-09 — Визначити залежності й перевірки вузького пілота

**Одна задача:** Конкретний аудит dependency cut і readiness matrix для human/self дослідження; потрібні child cards зареєстровані до запуску.

| Поле | Значення |
|---|---|
| Залежить від | S02-07, S00-10 |
| Gates | Немає для локальної роботи |
| Тип перевірки | tooling |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `docs/verification/pilot-delivery-scope.md`
- `roadmap/tasks.json`
- `tools/check_pilot_readiness.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `dependency_evidence` | Перевірити builder/manual-session та AI-linked S16/S17 залежності по actual code; зміна DAG тільки з доказом і збереженими acceptance. |
| `required_checks` | Auth/owner/paid/privacy/video/lifecycle/recovery/a11y/security/backup/operations та спосіб доставки включені явно. |
| `no_readiness_shortcut` | Документ не означає passed readiness; відсутній check → нова dependency/картка, не skipped. |
| `sale_boundary` | Research cohort не Pro; Plus/Pro повний склад і G_COMMERCE/G_PRODUCTION збережені; S13-07 policy не future AI integration. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Ця картка уточнює граф перед runtime delivery. Поточний S00-10 не видаляє старі dependencies. Результат аудиту не запускає зовнішній пілот.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/roadmap.py validate && python tools/check_pilot_readiness.py --scope
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
docs(product): [S16-09] pilot delivery scope
```

Evidence: `.workflow/evidence/S16-09.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
