# S05-08 — Уточнити нішеву пропозицію й публічний шлях

**Одна задача:** Зрозуміла аудиторія, приклад навчання/розбору, автор і чесні self/AI/human пакети у public/onboarding UI.

| Поле | Значення |
|---|---|
| Залежить від | S02-07, S05-03b |
| Gates | Немає для локальної роботи |
| Тип перевірки | e2e |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `server/templates/public/`
- `server/studio/public/routes.py`
- `tests/e2e/s05-08-focused-public-journey.spec.js`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `specific_value` | Відвідувач бачить кому допомагає Studio і приклад наступної дії; немає гарантій строку результату. |
| `honest_tiers` | Ціни, shared published catalog і trial contract незмінні; AI позначено; недоступна користь не продається. |
| `retained_inputs` | Onboarding не губить відповіді, UA/EN/themes/320/390/1440 і prelaunch readiness перевірені. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.



## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
npx playwright test tests/e2e/s05-08-focused-public-journey.spec.js --project=chromium
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(product): [S05-08] focused public journey
```

Evidence: `.workflow/evidence/S05-08.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
