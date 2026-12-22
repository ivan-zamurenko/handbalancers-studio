# S05-11 — Вибір рівня і пошук програми в кабінеті

Використати ті самі 4 рівні у розділі Програми та 12 двомовних чернетках. Пошук повертає лише дозволені сервером результати.

- Чотири рівні й мінімальні вміння, три теми на рівень, UA/EN та клавіатура.
- Після вибору теми показати результат пошуку у спільному каталозі або чесний порожній стан. Не відкривати редактор при 402 та не виводити чернетки у спільному каталозі.
- Усі 12 чернеток відповідають темам на двох мовах. Кожна має три різні послідовності вправ свого або нижчого рівня.

Підбір за темою виконує пошук за назвою через чинний API. Без зміни схем, платного доступу й публікації. Особистий план визначає тренер.

- `roadmap/tasks/S05-11_programme_routes.md`
- `roadmap/tasks.json`
- `docs/content/README.md`
- `docs/content/exercises.csv`
- `docs/content/programmes.csv`
- `tools/check_program_drafts.py`
- `server/templates/member/programs.html`
- `server/static/css/programs.css`
- `server/static/js/features/programs/catalog.js`
- `tests/e2e/s07-08-catalog.spec.js`

Перевірка `npx playwright test tests/e2e/s07-08-catalog.spec.js && python tools/check_program_drafts.py`. Коміт `feat(programs): [S05-11] guide members through four starting levels`.
