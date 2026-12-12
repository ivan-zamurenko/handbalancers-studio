# S02-07 — Підготувати перевірюваний протокол інтерв’ю й usability

**Одна задача:** Готові завдання, відбір учасників, privacy/consent, критерії й порожній журнал спостережень для 10 інтерв’ю та 5 usability.

| Поле | Значення |
|---|---|
| Залежить від | S02-06, S02-09 |
| Gates | Немає для локальної роботи |
| Тип перевірки | tooling |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `docs/research/studio-user-validation.md`
- `tools/check_user_validation.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `nonleading_tasks` | Питання про минулі реальні випадки до демонстрації; задачі без підказки відповіді. |
| `predeclared_criteria` | Запропоновані пороги, denominator, відмови й stop criteria записані до набору. |
| `no_fabricated_participants` | Учасники/результати не вигадані; підготовка не є проведеним дослідженням; outreach тільки за окремим дозволом. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Підготовка дозволена; нікому не надсилати запрошення. Пороги дослідження не стають фізичною методикою.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/check_user_validation.py
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
docs(ui): [S02-07] user validation protocol
```

Evidence: `.workflow/evidence/S02-07.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
