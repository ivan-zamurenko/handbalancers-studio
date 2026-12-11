# S06-08 — Підготувати перший повний навчальний маршрут

**Одна задача:** Власник затвердив prerequisites, демонстрації, cues, критерії, навантаження й правила повторної оцінки для першої групи.

| Поле | Значення |
|---|---|
| Залежить від | S07-09, S02-07 |
| Gates | G_METHOD, G_RULES |
| Тип перевірки | gate |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `docs/content/initial-handstand-route.md`
- `tools/check_learning_route.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `owner_method` | Немає вигаданих анатомічних норм/навантаження; зміст і межі перевіряє власник. |
| `complete_route` | Підготовка/прогресія, приклад, ціль, rest, insufficient evidence й readiness покриті. |
| `published_versions` | Контент використовує чинний immutable publish; all-paid shared catalog збережений. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.



## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/check_learning_route.py
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(product): [S06-08] initial learning route
```

Evidence: `.workflow/evidence/S06-08.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
