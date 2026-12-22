# S05-10 — Маршрут і вибір програми

Чотири зрозумілі рівні, чотири формати супроводу і робочий макет заняття на фото Івана.

## Перевірки

- `four_routes` — Чотири рівні за метою і вмінням з мінімумом на старті та прикладом заняття.
- `support` — Однакові чотири пакети й ціни незалежно від рівня. Видно відмінність ШІ та роботи Івана.
- `accessible` — Клавіатура, мовний перемикач, обидві теми та вузький екран зберігають вибраний рівень.
- `route_demo` — Десктопний макет відкриває Маршрут, фотографії лише власника. Навігація і приклад працюють без мережі.

Відокремити вибір програми від тарифу й технічної анкети. Без зміни доступу, оплати, API та схеми. Переписати заголовок і його очікування в s05-03 за прямим запитом власника.

Уточнення після перевірок. Спільні назви тарифів також читаються в анкеті. Перевірити точну англійську назву щотижневого відеорозбору Pro. Екран підписки має відповідати серверу щодо дат дії, відсутності пробного періоду Pro і Pro+ та заборони повторної купівлі за відкритої підписки.

## Файли

- `roadmap/tasks/S05-10_route.md`
- `roadmap/tasks.json`
- `docs/decisions.md`
- `docs/content/market-and-routes.md`
- `server/studio/public/routes.py`
- `server/studio/public/levels.py`
- `server/templates/public/index.html`
- `server/templates/public/levels.html`
- `server/templates/public/plan_cards.html`
- `server/templates/member/subscription.html`
- `server/static/css/school.css`
- `server/static/css/billing.css`
- `server/static/js/features/public/levels.js`
- `tests/e2e/s05-10-route.spec.js`
- `tests/e2e/s05-03-public-pages.spec.js`
- `tools/previews/training-flow/app.js`
- `tools/previews/training-flow/flow.css`
- `tools/previews/training-flow/export-route.mjs`
- `server/static/js/features/billing/checkout.js`
- `tests/e2e/s13-08-billing-ui-flow.spec.js`
- `tests/e2e/onboarding-entry.spec.js`

Перевірка `npx playwright test tests/e2e/s05-10-route.spec.js`. Коміт `feat(public): [S05-10] route and coaching options`.
