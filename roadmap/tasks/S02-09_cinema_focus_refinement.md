# S02-09 — Перенести погоджений Cinema в інтерактивний Focus

**Одна задача:** Одна композиція media → опис → факт, компактна типографіка й прямокутний rest popup.

Залежність: S02-06. Gates: немає. Тип: e2e. Початковий статус todo; фактичний — `.workflow/state.json`.

## Контекст і межі

`docs/design/cinema-focus.md`. Зміна погодженої композиції S02-06 лише в mode=focus. Фото — згенерований placeholder лише вільної стійки, не відеоурок. Без API/DB/provider/private media. Реєстрація картки, spec, decisions, README та workflow входять у цей commit.

## Файли відповідальності

- `tools/previews/training-flow/app.js`
- `tools/previews/training-flow/flow.css`
- `tools/previews/training-flow/assets/cinema-handstand.png`
- `tools/previews/training-flow/README.md`
- `tools/previews/training-flow/cinema-browser-check.mjs`

## Acceptance

| Сценарій | Результат |
|---|---|
| cinema_flow | Відповідне вправі медіа → окремий опис → результат; одна головна дія видима на 390/320; згорнуті план/дії. |
| readable_metadata | Компактні Вправа/Підхід/Ціль, повні доступні назви; rest показує актуальну наступну вправу та підхід; завершення без вигаданого наступного. |
| elegant_rest | Прямокутний desktop popup, круговий countdown, dim+blur; дві тональні кнопки в один ряд на 1440/390/320, green +30 першою, red skip другою, hit area ≥48px; без visible collapse hint. |
| preserved_behavior | Escape/backdrop collapse, focus trap/return, expiry без log, pause/reload/draft, zero/blank/full/partial, старі 7 варіантів збережені. |
| visual_matrix | 1440/390/320, UA/EN, dark/light: усі 4 вправи, rest, error, plan/actions, pause/example/completion; особистий screenshot review, без overflow. |

## Перевірка й доставка

Виконуваний geometry/behavior RED → реалізація → GREEN. State tests та Focus/історичний browser-check; screenshots у gitignored private-evidence. Read-only review, selective staged diff і secret check. Без production змін, deploy чи hosted даних.

```sh
PLAYWRIGHT_BROWSERS_PATH=.local-tools/playwright-browsers .local-tools/node-v24.21.0-darwin-arm64/bin/node tools/previews/training-flow/cinema-browser-check.mjs
```

```text
feat(ui): [S02-09] cinema focus refinement
```

Evidence: `.workflow/evidence/S02-09.json`. Потім S02-07 — протокол usability.
