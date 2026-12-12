# Безпека й одночасна робота 1000 учнів

Дата: 2026-12-12. Доручення власника — перевірити поточний продукт і виправити
відтворені вразливості. Це журнал фактів, виправлень і неперевірених меж,
не сертифікат відсутності всіх вразливостей.

## Межі

Чинний server runtime: auth, профіль, анкета, test-mode billing. Cinema,
тренування й AI наразі мають synthetic preview; їхню майбутню серверну
продуктивність не можна виміряти на цьому коді. Локальні probes не надсилають
трафік production, Supabase hosted, Stripe чи іншим живим провайдерам.
Секрети, приватні відео й клієнтські дані в дослідження не включаються.

1000 відкритих сесій не дорівнюють 1000 одночасним HTTP-операціям. Початкова
модель для майбутнього staging: 1000 synthetic учнів, звичайна дія раз на
30 секунд (близько 33 логічних дій/с, HTTP/DB fan-out виміряти окремо), окремі хвилі входу/оновлення сесій та
збереження після підходу. Це припущення для тесту, не виміряна поведінка.
Фінальні SLO й кількість workers визначаються вимірюванням на вибраному
середовищі з реальним тренувальним API. Зовнішні сервісні ліміти — окремий gate.

## Знахідки та перевірки

| ID | Факт до виправлення | Рішення / стан |
|---|---|---|
| R1 | 1000 незавершених JSON body одночасно чекають receive; byte cap не обмежує час | S16-10: admission максимум 64 активних HTTP на app/process, 503 + Retry-After для надлишку, 10 с на читання всього body, 408 після deadline |
| R2 | Кожне timezone validation сканує доступні часові пояси до авторизації; 30 локальних валідацій ≈0.61 с | S16-10: одна immutable cached allowlist на процес, невідомий пояс досі відхиляється |
| R3 | Очікувачі refresh опитують БД кожні 50 мс протягом загального бюджету 6 с | S16-11: bounded exponential backoff+jitter; real-PG RED68 transactions/waiter → GREEN≤14/6с, lease/fencing/logout збережені |
| R4 | Кожен дозволений portal POST викликає Stripe; quota користувача немає | S16-13: 3 provider starts/min/customer, atomic DB counter до мережі, 429/Retry-After60; failures теж витрачають budget |
| R5 | Same-key checkout у стані creating повторює provider calls паралельно | S16-13: 60s durable token lease, 5 provider chains/min/attempt; same-key busy повертає persisted creating view; stale finalize/release fenced, key/expiry збережено |
| R6 | Web+worker/auth+worker/auth+web приймалися guards; web/worker table ownership теж. Real-PG web table owner бачить і змінює чужий synthetic row | S16-12: mixed runtime memberships і table-owner chain відхиляються. Misconfiguration bypass, не звичайна user privilege escalation; 15 нових real-PG cases |
| R7 | Попередній security review має непідтверджену ротацію розкритого ключа | Операційний gate з docs/security-review-2026-11-07.md; не закривати кодом або без перевірки ротації |

Крім описаного R6, у перевірці auth/accounts/billing інших підтверджених
обходів ownership, CSRF, paid guard чи виконуваних dynamic DOM sinks не знайдено. Це обмежений висновок
щодо переглянутого коду. Existing guards: strict Origin/CSRF, DB quotas
для auth, encrypted token store, JWT allowlist/JWKS singleflight, narrow
DB roles/RLS, revision checks, refresh fencing, statement/lock deadlines.
Webhook перевіряє підпис/timestamp/test mode та deduplication; платежі
не перезаписуються. Прямі Stripe calls у тестах замінюються contract fake,
а ownership/concurrency перевіряються тільки на справжньому isolated PostgreSQL.

## S16-10: межі захисту

Admission не створює чергу; кожен завершений/скасований запит повертає слот.
Слот утримується до завершення downstream, включно з cancellation-safe DB
роботою. Deadline стосується читання body, не виконання транзакції. Byte cap
64 KiB збережено. GET/HEAD /health/live обходять admission для liveness;
інші методи й маршрути — ні. Error envelope, request ID, no-store і security
headers збережено. Allowlist timezone оновлюється після перезапуску процесу
з новою tzdata, а не для кожного запиту.

64 — консервативний початковий ліміт активної роботи одного ASGI app/process,
не обмеження кількості учнів і не глобальний distributed budget. Поточні
DB pools обмежені: auth 5, web 5, billing 3 на процес, overflow 0. Треба
узгодити workers × pools із лімітом PostgreSQL, залишивши резерв міграціям
та адміністративним операціям. Multiprocess deployment потребує edge/global
rate limits. ASGI middleware не захищає від накопичення TCP-з'єднань чи
повільних HTTP headers до створення ASGI scope: потрібні proxy/server limits.

Локальний probe 1000 одночасних незавершених body перевіряє bounded resource
usage і доступність liveness. Він **не доводить** p95, пропускну здатність,
справедливість admission чи безперервну роботу 1000 реальних учнів.
Рекомендації обмежувати час, ресурси та вартість ранньої обробки узгоджені з
[OWASP Denial of Service Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Denial_of_Service_Cheat_Sheet.html).

## Послідовність завершення аудиту

1. S16-10: executable RED → GREEN, HTTP/auth regressions, незалежне review.
2. Isolated PostgreSQL: refresh, billing amplification, role hardening;
   окрема картка на зв'язаний набір змін, без одночасних writers.
3. Dependency advisories для locked Python/npm, фактичний результат і fixes.
4. Зафіксувати regression coverage і залишкові deployment/provider gates.
5. Після появи тренувального runtime провести контрольований staging load
   за погодженою моделлю, а не називати кількість ASGI probes capacity proof.

Перший isolated DB запуск зупинився до pytest: `Local Docker database cannot
be verified`. Причина — типовий Docker socket замість чинного Colima studio-s01.
Явний DOCKER_HOST до локального socket усунув blocker; start/reset/provision
не виконувалися. Три вузькі real-PG тести portal owner, parallel checkout і
parallel refresh пройшли.

Locked dependency advisory audit: pip-audit 2.10.1 — 44 Python dependencies,
0 відомих вразливостей і 0 skipped; npm audit — 3 dependencies, 0 advisories.
Lockfiles не змінено. Це стан бази advisories під час запуску, не гарантія
відсутності невідомих вразливостей. Деталі команд — у S16-10 evidence.


## S16-13: billing provider admission

Additive migration0017 після фактичного0016 додає поля на existing customers/
attempts; нових довільно зростаючих quota buckets немає. Portal budget3/min
окремий для кожного customer. Checkout budget5/min рахує виграні provider
chains; busy same-key і replay open не витрачають його. Один active attempt
на user лишається DB invariant. Window використовує DB time. Retry-After60
є верхньою межею до нового вікна, не обіцянкою точного часу до секунди.

Квота й claim комітяться до мережі; provider failure не відкочує витрачений
budget. Lease60s дозволяє відновлення після crash; він не гарантує завершення
Stripe I/O рівно за60s. Саме тому незмінний provider key і token/expiry fencing
залишаються обов'язковими. Старий worker не повертає свій непідтверджений URL
і не стирає successor token; route повертає заново прочитаний persisted view.
Existing completed/expired state не відкривається повторно. Внутрішні counters
і lease tokens не додані до browser response. UI already підтримує creating
і generic failed-request state; нового UI чи live Stripe roundtrip не було.

## Конкретні gates перед роботою 1000 реальних учнів

Ці пункти не закриті локальними regression tests і не є знайденими HTTP exploits:

- **Edge/server:** TCP/header/keep-alive/body/time/concurrency limits до ASGI;
  явні trusted proxy IP, перевірка spoofed forwarding headers і спільного NAT.
  За proxy неправильний client IP може дати всім учням спільну auth quota.
- **DB connections:** максимум13 × web processes +3 × billing workers + резерв
  під міграції/операторські дії. Порівняти з реально доступними connections та
  pooler settings. Чинний pool overflow0 збережено.
- **Метрики (S16-03):** route-template p50/p95/p99, причини408/429/503,
  admission occupancy/rejects, DB pool wait/timeouts, CPU/RSS/event-loop lag,
  refresh/provider latency/errors. Не додавати cookie/email/token/body у labels.
- **Worker/readiness:** /health/live — тільки liveness. Потрібні bounded DB
  readiness й worker heartbeat/backlog/oldest-pending/exhausted-retry metrics.
  Чинний worker обробляє максимум10 events за loop, потім sleep5s; верхня
  оцінка без network latency ≈2 event attempts/s/worker, не виміряна capacity.
- **Retention (S16-04):** bounded очищення завершених auth attempts, expired/
  revoked sessions і старих auth quota buckets; окреме правило webhook payloads.
  Платіжні факти й deduplication history не видаляти як технічний смітник.
- **Staging load (S16-05):** synthetic accounts, ramp100→500→1000, steady run,
  burst і recovery; dashboard/profile/subscription/login paths; окремо same-NAT,
  synchronized refresh, slow provider і DB saturation. До запуску зафіксувати
  SLO/error budget. 33 logical actions/s не підміняти33HTTPrequests/s.
- **Hosted providers/config:** актуальні grants/RLS/exposed schemas, Supabase
  redirects/MFA/rate limits/CAPTCHA, Stripe test roundtrip і deployment target
  перевіряються окремо. Наявність секретів не дає дозволу запускати ці дії.

## Ротація ключа: виправлення попереднього плану

R7 досі відкритий. Потенційно розкритий TOKEN_ENCRYPTION_KEY не друкувався й
не змінювався в цьому аудиті. Зараз він також шифрує retained webhook payloads:
лише logout і заміна env більше не є достатньою процедурою.

Залежні ciphertext columns: studio_private.web_sessions.encrypted_tokens,
studio_private.auth_attempts.encrypted_verifier та
studio_private.webhook_events.encrypted_payload. Auth factory використовує
key_id v1, web і billing worker — billing-v1. TokenCipher може читати кілька
версій, але factories нині налаштовані на один env key та hardcoded IDs.
Reconciler читає Stripe за event_type/object_id і наразі не decrypt-ить payload;
успішний worker smoke не доводить, що старі encrypted payloads збережені.

Перед операторською ротацією потрібен окремий локальний synthetic dry-run:

1. Старий/новий ключ тільки в пам'яті; приклади всіх трьох envelope types,
   усіх retained webhook states і local reconciliation events.
2. Re-encrypt bounded batches зі збереженням AAD; для webhook —
   (stripe-event,event_id). Порівняння plaintext тільки в пам'яті, у звіті
   кількості/pass-fail. Corrupt envelope зупиняє перехід, не губиться мовчки.
3. Переривання/restart, відсутність пропущених старих key_id, backup/restore;
   визначити долю backups до остаточного вилучення старого ключа.
4. Review конкретного transition tooling/config; maintenance window всіх
   web/auth/webhook/billing writers. Новий webhook ingress у вікні відповідає
   retryable failure. Потрібне окреме доручення на actual secret-store changes
   і mass logout відповідно до AGENTS/owner gates; цього не виконували.
5. Новий login/refresh/logout, відмова старим cookies/CSRF, decrypt retained
   webhook payloads, deduplication і payment history. Local revoke не є
   підтвердженням upstream revoke. Старий ключ не повертати в active runtime.

Це підготовлений scope переходу, **не виконана ротація і не готовий rotation tool**.


## Фактичний підсумок локальної перевірки

S02-07: owner walkthrough protocol, commit62d29aa. S16-10: HTTP limits,
commita04e993; S16-11: refresh polling, commit9d03032; S16-12: role isolation,
commit9ab6e5c. S16-13: billing quotas/lease/fencing, SHA повідомляється після
commit. Картки та evidence містять конкретні RED/GREEN й review results.

Підсумковий server suite: **720 passed**, без skips, одна чинна Starlette
TestClient deprecation warning. Запуск через isolated local stack, явні
Colima socket/локальний CLI PATH та pytest --import-mode=importlib (однойменні
contract/integration файли конфліктують у типовому import mode). Окремий
billing/migrations/entitlement набір196 passed. Ruff/format/mypy clean,
незалежний code review без блокувальних зауважень. UI source
не змінювався; віддалені міграції, live payments і deploy не виконувалися.

Висновок обмежений поточним кодом і цими перевірками. Не доведено відсутність
усіх можливих вразливостей, production capacity1000 або завершення R7.
