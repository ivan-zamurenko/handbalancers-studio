# Локальні інструменти та команди

## Робоче середовище

Працюємо в наявному корені цього репозиторію, гілка `task/execution-v4`.
FastAPI runtime, міграції, локальний Supabase та public/auth UI вже є.
Не створювати вкладений execution-v4 або новий робочий проєкт.
Історичні матеріали kit у references не визначають поточну готовність.

```sh
.venv/bin/python tools/roadmap.py validate
.venv/bin/python tools/roadmap.py next
```

Поточний стан — `.workflow/CURRENT.md`; структура й запуск — README.md.

## Версії та встановлення

Python/Node/uv та залежності зафіксовано в `.python-version`, `.node-version`,
`pyproject.toml`, `package.json`, `uv.lock` і `package-lock.json`.
`docs/toolchain-lock.md` зберігає докази початкового вибору й подальші доповнення.
Не оновлювати залежності під час не пов’язаної з цим задачі.

```sh
uv sync --locked
npm ci
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.local-tools/playwright-browsers"
npx playwright install chromium
uv run --locked python tools/serve_preview.py
```

Це credential-free preview на `127.0.0.1:8000`. Налаштований Auth runtime:

```sh
uv run --locked --env-file .env.local uvicorn studio.main:create_app --factory --host 127.0.0.1 --port 8000
```

Файл середовища підключається явно; секрети не зберігати в Git чи логах.
Наявний ключ шифрування не перегенеровувати для звичайного перезапуску.

## Перевірки

```sh
uv run --locked python tools/checks.py
uv run --locked pytest server/tests/unit server/tests/contracts server/tests/security/auth -q
npm run test:js
npx playwright test
```

Playwright використовує один неназваний Chromium project, власний порт 8765
і явні local-test налаштування. `--project=chromium` у старих картках не відповідає
поточному config; потрібен запуск без цього прапорця.

DB/RLS/concurrency перевірки виконуються лише на ізольованому test stack:

```sh
uv run --locked python tools/local_stack.py prepare test
uv run --locked python tools/local_stack.py start test
uv run --locked python tools/local_stack.py provision-migrations test
uv run --locked python -m tools.check_migrations
```

Для першої перевірки порожніх продуктових схем можна додати `--fresh`;
на вже мігрованій тестовій БД цей прапорець навмисно відхиляє запуск.

`local-dev` і `local-test` мають окремі порти, project IDs та volumes.
Перед записами integration harness перевіряє loopback/project/port/test marker.
SQLite не замінює PostgreSQL RLS/locks. Не запускати наведені test-команди
проти хмарної БД; cloud tooling має окрему авторизацію й перевірки.

## Межі доказів

Local unit/browser/integration GREEN не підтверджує hosted OAuth, email,
Stripe або production readiness. Невиконані зовнішні перевірки зберігаються
в state/evidence. Наявність CLI чи ключа не є дозволом на deploy або витрати.

## Локальний запуск із базою та поштою

Для вже запущених локальних контейнерів Supabase із застосованими міграціями
використовуйте окремі облікові записи служб. CLI Supabase має бути в PATH.
Профілі dev і test мають різні порти, томи, паролі та ключі шифрування.
Команди не завантажують файл середовища й не приймають URL підключення.

```sh
uv run --locked python -m tools.local_runtime provision dev
uv run --locked python -m tools.local_runtime provision test
uv run --locked python -m tools.local_runtime verify dev
uv run --locked python -m tools.local_runtime verify test
uv run --locked python -m tools.local_runtime smoke test
uv run --locked python -m tools.local_runtime serve dev
```

Команда `provision` створює три локальні логіни з членством в окремих групах
web, auth і worker. При повторі вона перевіряє наявні підключення й не змінює
паролі. Зберігайте приватний файл `runtime.json` відповідного профілю лише в
ігнорованій директорії `.local-tools/supabase/` із правами 0600. Якщо бракує
частини ролей або файл втрачено, повторний запуск зупиниться без скидання
паролів. Відновіть вихідні локальні дані доступу з приватної копії.

`verify` порівнює ревізію і моделі та перевіряє права через з’єднання лише для
читання. `smoke test` створює синтетичний акаунт у тестовій базі, підтверджує
код через локальну пошту, звіряє профіль і перевіряє відмову після виходу.
Обліковий запис і тестовий лист залишаються у тестовому середовищі.
`serve dev` запускає застосунок на `http://127.0.0.1:8000`. Пошта доступна в
локальному Mailpit на `http://127.0.0.1:54324`. Платежі та Google вимкнені.
