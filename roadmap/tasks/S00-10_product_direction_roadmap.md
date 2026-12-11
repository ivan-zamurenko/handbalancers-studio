# S00-10 — Уточнити roadmap під повний навчальний цикл

**Одна задача:** Зареєстровані окремі UX/research/content/planning/pilot задачі; чинні виконані задачі, gates й тарифи збережені.

| Поле | Значення |
|---|---|
| Залежить від | S00-09 |
| Gates | Немає для локальної роботи |
| Тип перевірки | tooling |
| Початковий статус | todo; фактичний стан у `.workflow/state.json` |

## Контекст

- `docs/plans/2026-12-11-product-direction.md`
- `docs/contracts.md`
- `docs/owner-gates.md`

## Файли відповідальності

- `roadmap/tasks.json`
- `roadmap/ROADMAP.md`
- `roadmap/MILESTONES.md`
- `docs/plans/2026-12-11-product-direction.md`
- `docs/decisions.md`
- `tools/tests/test_roadmap.py`

Сусідні imports/переклади/tests дозволені лише для цієї функції. CURRENT/state/evidence оновлює integrator. Шляхи майбутніх реалізацій не означають, що код уже існує.

## Acceptance

| Сценарій | Очікуваний результат |
|---|---|
| `preserve_history` | Усі попередні states/gates і completed definitions незмінні; нові функції todo. |
| `valid_graph` | Усі картки/read paths існують; DAG без циклів, JSON/картки/індекси узгоджені. |
| `focus_first` | Після цієї картки selector обирає S02-06; synthetic preview не закриває runtime/research. |
| `honest_delivery` | Визначені research, методика, missing planning UI і окремий аудит pilot readiness; ніякого fake Pro або пропуску security. |

## Контракти та межі

Чинні API; нові контракти не вводити без явного опису всередині задачі.

Немає DDL у документаційних/preview задачах. Для runtime revision визначається від actual head.

Поточне доручення: скоригувати roadmap і почати. Один writer, read-only review; не включати сторонні Todo Tree чи analysis зміни.

## Виконання

Для коду: виконуваний тест → спостережуваний RED по відсутній поведінці → мінімальна реалізація → GREEN → affected regressions. Документацію перевіряє відповідний validator, без фіктивних тестів. Недоступна зовнішня перевірка — env_blocked, не passed.

Для UI: особисто переглянути актуальні screenshots 1440/390, обидві теми, UA/EN; 320 для ширини/адаптивності, keyboard, empty/loaded/error та збереження введення. Shared CSS перевіряється на всіх поточних споживачах. Real DB/RLS/concurrency там, де є серверні записи.

Команда після створення відповідного harness:

```sh
python tools/roadmap.py validate && python -m unittest discover -s tools/tests -p test_roadmap.py -v
```

Read-only review, selective staged diff і перевірка секретів. Один основний GREEN commit у task/execution-v4; push тільки підтвердженому origin. Немає merge/live charges/deploy/hosted mutations цим дорученням.

```text
docs(roadmap): [S00-10] product direction roadmap
```

Evidence: `.workflow/evidence/S00-10.json`. Власний SHA не записувати в той самий commit. Зберігати стару роботу й навчальні вправи власника.
