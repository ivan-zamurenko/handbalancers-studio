# S02-08 — Перевірити Focus на реальних учасниках

**Одна задача:** Спостереження за 10 інтерв’ю/5 usability, конкретні UX findings і повторна перевірка критичних виправлень.

| Поле | Значення |
|---|---|
| Залежить від | S02-07 |
| Gates | G_PRIVACY |
| Тип перевірки | gate |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `docs/research/studio-usability-findings.md`
- `tools/check_user_validation.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `actual_sessions` | Реальні добровільні учасники за погодженим набором/consent; немає synthetic user evidence. |
| `critical_path` | Start/log/rest/pause/leave/full-partial/no-video/report nextstep без підказок; зафіксовані помилки й hesitation. |
| `privacy_and_decision` | Публічний звіт без персональних даних, фактичні denominator і рішення; немає учасників — env_blocked. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Gate privacy не замінює явного дозволу на контактування. Наявний дозвіл на локальну розробку не означає outreach.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/check_user_validation.py --observations
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(ui): [S02-08] observed usability
```

Evidence: `.workflow/evidence/S02-08.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
