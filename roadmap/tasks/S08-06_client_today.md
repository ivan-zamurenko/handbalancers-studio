# S08-06 — Собрать C1 по реальным данным

**Одна задача:** Следующее занятие, empty state, текущая основная программа и правильный CTA.

| Поле | Значение |
|---|---|
| Порядок | 64 / 134 |
| Модуль | planning |
| Зависит от | S08-05, S02-06 |
| Внешние gates | Нет для локальной реализации |
| Тип проверки | e2e |
| Статус при выдаче | todo |

## Прочитать один раз для этой задачи
- `docs/contracts.md`
- `docs/plans/2026-12-11-product-direction.md`
- `docs/database-invariants.md`
Точечные ссылки в этих документах открывать по необходимости. Не перечитывать references/v3 целиком.

## Разрешённая область изменений
- `server/studio/planning/queries.py`
- `server/templates/member/dashboard.html`
- `server/static/js/features/member/today.js`
- `tests/e2e/s08-06-client-today.spec.js`

Соседний import/registry разрешён только для подключения этой функции. Расширение scope сначала записать в evidence. `.workflow/CURRENT.md`, `.workflow/state.json` и evidence текущей задачи — допустимые служебные изменения. Пути являются целевыми: большинство runtime/test-файлов ещё не существует.

## Сначала тесты
| Тест | Что обязан доказать |
|---|---|
| `next_actual_occurrence` | Карточка ссылается на существующий planned occurrence. |
| `empty_plan_waiting` | Без назначения нет выдуманного тренировочного имени. |
| `theme_responsive_c1` | Light/dark, 390/1440, нет overflow. |
| `focused_today` | Одна головна дія Start/Resume за наявними API; history/review до S09-09/S10-09 мають чесний empty/unavailable стан, без fake future data; UA/EN/mobile за Focus. |

Команда проверки (создать test-файл до реализации):
```sh
npx playwright test tests/e2e/s08-06-client-today.spec.js --project=chromium
```

Ожидаемый RED: как минимум один из новых тестов выявляет именно отсутствующее поведение текущей карточки. Ошибки настройки исправляются отдельно и не выдаются за TDD-доказательство. Для чисто инфраструктурной задачи проверяется её реальная гарантия, а не assert(true).

## HTTP / компонентный контракт
GET /api/me/plan; GET /api/me/calendar?from=&to=; bounded interval и ownership.

## Изменение данных
Нет изменения схемы.
Автоматическая генерация Alembic — черновик: проверить вручную ограничения, grants/RLS, downgrade/forward-repair, schema qualifiers. Не применять к старой/production БД.

## Выполнение
1. Проверить зависимости, рабочую ветку и узкий diff. Загрузить только файлы текущей карточки и связанные типы.
2. Написать тесты поведения из таблицы ниже. API/инварианты берутся из карточки, не из будущей реализации.
3. Запустить указанную команду и записать реальный RED. Причина — отсутствующая функция/нарушенная ожидаемая гарантия, не выключенная БД или отсутствующий пакет.
4. Реализовать минимальную ответственность этой карточки. При новом model/FK создать только указанную миграцию, grants/RLS и негативные проверки.
5. Получить GREEN этой команды; запустить затронутый regression subset. Для UI открыть 390/1440 и обе темы; для DB выполнить upgrade на чистой test-среде и isolation/concurrency checks.
6. Убрать дублирование только внутри затронутого кода. Повторно проверить изменившиеся зависимости, не прогонять неизменённый полный suite по кругу.
7. Обновить evidence/CURRENT/state. Проверить diff/secrets, создать один GREEN-коммит с тестами и реализацией. Push только в подтверждённый remote ветки задачи. Не делать автоматический merge/deploy.

## Особые условия
До S09 Start не показывает фиктивную завершённую тренировку: control явно feature-disabled или route not yet exposed.

## Критерий завершения
Все указанные проверки действительно выполнены в заявленной среде; обязательные отказы и repeat/concurrency cases сохранены. Нет skip/xfail вместо требуемой гарантии. Новый API подключён в app только после соответствующих guards. Нет фиктивных данных в production-экране. Есть проверяемый результат и узкий diff.

Если зависимость/ключи недоступны, сохранить blocker и перейти только к следующей реально доступной независимой задаче. Нельзя объявить внешнюю функцию готовой по mock. Возникший дефект чужого модуля получает отдельную карточку, не скрытый rewrite.

## Коммит и передача
Ветка после baseline: `task/s08-06-client-today`.
```sh
git diff --check
git status --short
# Stage ONLY reviewed paths from this task; never blindly git add .
git diff --cached --stat
git diff --cached --check
git commit -m "feat(planning): [S08-06] client today"
# After remote and branch authorization: git push -u origin <task-branch>
```
Шаблон команды push намеренно не исполняется с неподтверждённым origin. Если remote отсутствует — локальный commit и push_status=pending, не blocker кодирования.

Evidence: `.workflow/evidence/S08-06.json` по шаблону. Собственный SHA коммита не записывать внутрь того же коммита: branch/ref и base SHA до commit, итоговый SHA — в ответе/следующем checkpoint. Интегратор отмечает task done после проверки; dependency для следующего writer должна быть реально в его checkout.

## Погоджений UX 2026-12-11

Інтегрувати перевірений Focus із S02-06, замінюючи synthetic state реальним API.
Чинні acceptance/owner/paid/revision/ACK зберігаються; прототип не є server evidence.
