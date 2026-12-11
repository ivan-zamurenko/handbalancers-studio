# S02-06 — Зібрати один Focus-прототип повного заняття

**Одна задача:** Один синтетичний цикл з простим mobile UI, rest/pause popup, домашкою і видимим next-step звіту.

| Поле | Значення |
|---|---|
| Залежить від | S00-10, S02-02, S02-03, S02-04 |
| Gates | Немає для локальної роботи |
| Тип перевірки | e2e |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `tools/previews/training-flow/app.js`
- `tools/previews/training-flow/state.js`
- `tools/previews/training-flow/flow.css`
- `tools/previews/training-flow/content.js`
- `tools/previews/training-flow/gallery.js`
- `tools/previews/training-flow/README.md`
- `tools/previews/training-flow/state.test.mjs`
- `tools/previews/training-flow/focus-browser-check.mjs`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `rest_exact_actions` | Popup із dim backdrop, circle mm:ss; рівно дві кнопки: зелена +30 секунд першою, червона Пропустити другою; repeated +30 і countdown zero. |
| `rest_pause_recovery` | Rest зберігається при reload, pause заморожує; touch/Escape collapse без skip; leave-paused→overview→resume зберігає session/чернетку/залишок. |
| `honest_facts` | Rest не записує/не пропускає підхід; blank/zero/skipped різні; явні full/partial finish; немає автоматичних доданих logs. |
| `focused_layout` | Компактний приклад, поле й одна головна дія на mobile; план/другорядні дії розкриваються; report одразу пояснює наступне заняття. |
| `accessibility_visual` | 1440/390/320 UA/EN light/dark, keyboard/focus/reduced motion, overflow та sticky; screenshots особисто переглянуті. |
| `preserve_variants` | Старі сім макетів і їх sessionStorage ізольовані; existing state/browser checks проходять; лише synthetic дані. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Режим ?mode=focus у чинному preview, без нового продукту. Перевірені залежності index/art/gallery файлів дозволені для tracking існуючого untracked preview; попередній baseline зберегти. Не змінювати production CSS/API, не видавати sessionStorage за server persistence.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
.local-tools/node-v24.21.0-darwin-arm64/bin/node --test tools/previews/training-flow/state.test.mjs && PLAYWRIGHT_BROWSERS_PATH=.local-tools/playwright-browsers .local-tools/node-v24.21.0-darwin-arm64/bin/node tools/previews/training-flow/focus-browser-check.mjs
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
feat(ui): [S02-06] focused training prototype
```

Evidence: `.workflow/evidence/S02-06.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
