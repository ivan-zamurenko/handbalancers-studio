# S01-08 — Перевірити локальний запуск з ізольованими логінами

Підключити локальні dev і test під ролями сервісів застосунку. Виклик provision окремий від перевірки. Тести не створюють ролі автоматично.

## Перевірки

- Реальні підключення напряму, рівно одна групова роль на логін, перевірка web/auth/worker без SET ROLE.
- Перевірені контейнери та loopback, секрети у 0600 поза Git, без виводу, відмова стороннім параметрам і неперевіреним файлам.
- Повтор без зміни паролів. Звірка head, ORM та ізоляції read-only на обох профілях.
- Лише local test, реєстрація, код з локальної пошти, читання профілю, вихід.

## Межі змін

tools/local_runtime.py, tools/tests/test_local_runtime.py, docs/toolchain.md. Лише локальні LOGIN з правами наявних груп, без змін схеми та хмари.

```sh
python -m pytest tools/tests/test_local_runtime.py -q && python -m tools.local_runtime verify test && python -m tools.local_runtime verify dev && python -m tools.local_runtime smoke test
```

Коміт `feat(database): [S01-08] verify isolated local service logins`.
