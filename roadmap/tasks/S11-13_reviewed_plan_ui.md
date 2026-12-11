# S11-13 — З’єднати review із майбутнім планом

**Одна задача:** Тренер бачить контекст, обирає source версію, preview before/after, підтверджує apply; клієнт бачить причину наступного заняття.

| Поле | Значення |
|---|---|
| Залежить від | S11-05, S10-09, S02-06 |
| Gates | Немає для локальної роботи |
| Тип перевірки | e2e |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `server/templates/coach/review_plan.html`
- `server/templates/member/feedback.html`
- `server/static/js/features/planning/review-plan.js`
- `tests/e2e/s11-13-reviewed-plan.spec.js`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `review_to_apply` | Опублікований review→дозволена нова/похідна версія→preview→atomic apply→клієнтська причина. |
| `immutability_revision` | Stale revision/started occurrence/completed history захищені на сервері; published дерево не редагується. |
| `owner_entitlement` | Права тренера й актуальний тариф перевірені; private notes не клієнтський feedback. |
| `honest_unchanged` | Без зміни є пояснення повторення, без достатніх даних немає висновку; UA/EN/themes/error input preserved. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.



## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
npx playwright test tests/e2e/s11-13-reviewed-plan.spec.js --project=chromium
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(product): [S11-13] reviewed plan ui
```

Evidence: `.workflow/evidence/S11-13.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
