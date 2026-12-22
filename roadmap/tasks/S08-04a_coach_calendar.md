# S08-04a — Попередній перегляд і запис календаря тренером

Зберегти вибір тренера та розклад клієнта однією командою з перевіркою джерела й доступу. Потрібно для S08-05. Сервіси S08-03 і S08-04 працюють від імені клієнта. Підміняти його особу не можна.

Розширення чинного POST /api/coach/clients/{id}/assignments, без нового публічного маршруту. 0038 — вузька операція з повноваженнями тренера, без нових таблиць.

## Перевірки

- `preview_before_confirmation` — Уповноважений тренер отримує точні дати, номер версії і перелік змін без запису у графік.
- `calendar_commit` — Підтвердження атомарно створює призначення, тижні й заняття за вибраними днями без вигаданого часу.
- `replace_future_only` — Заміна скасовує тільки заплановані заняття попередньої основної програми від дати заміни. Минулі, розпочаті, завершені й додаткові лишаються.
- `stale_and_replay` — Зміна контексту, повтор і паралельне підтвердження не створюють дублікатів.
- `closed_access` — Чужий клієнт, втрата доступу, неоплачений тариф, відсутній графік чи приватна програма не дають записати зміни.

Складний підбір навантаження поза цією карткою. Попередній перегляд детермінований.

## Файли

- `roadmap/tasks/S08-04a_coach_calendar.md`
- `roadmap/tasks/S08-05_coach_assignment_ui.md`
- `roadmap/tasks.json`
- `roadmap/stages/S08.md`
- `docs/contracts.md`
- `server/studio/planning/assignments.py`
- `server/studio/accounts/coach_routes.py`
- `server/alembic/versions/0038_coach_calendar.py`
- `server/tests/integration/planning/test_coach_calendar.py`
- `server/tests/integration/database/test_migration_baseline.py`
- `server/tests/integration/onboarding/test_entitlement_projection.py`

Перевірка `uv run pytest server/tests/integration/planning/test_coach_calendar.py -q`. Коміт `feat(planning): [S08-04a] coach calendar`.
