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
30 секунд (близько 33 запитів/с), окремі хвилі входу/оновлення сесій та
збереження після підходу. Це припущення для тесту, не виміряна поведінка.
Фінальні SLO й кількість workers визначаються вимірюванням на вибраному
середовищі з реальним тренувальним API. Зовнішні сервісні ліміти — окремий gate.

## Знахідки та перевірки

| ID | Факт до виправлення | Рішення / стан |
|---|---|---|
| R1 | 1000 незавершених JSON body одночасно чекають receive; byte cap не обмежує час | S16-10: admission максимум 64 активних HTTP на app/process, 503 + Retry-After для надлишку, 10 с на читання всього body, 408 після deadline |
| R2 | Кожне timezone validation сканує доступні часові пояси до авторизації; 30 локальних валідацій ≈0.61 с | S16-10: одна immutable cached allowlist на процес, невідомий пояс досі відхиляється |
| R3 | Очікувачі refresh опитують БД кожні 50 мс протягом загального бюджету 6 с | S16-11: bounded exponential backoff+jitter; real-PG RED68 transactions/waiter → GREEN≤14/6с, lease/fencing/logout збережені |
| R4 | Кожен дозволений portal POST викликає Stripe; quota користувача немає | Далі: atomic per-user quota до зовнішнього виклику, реальний DB concurrency test |
| R5 | Same-key checkout у стані creating повторює provider calls паралельно | Durable key уже захищає від подвійної покупки; потрібне окреме обмеження amplification без DB lock під час мережі |
| R6 | Web+worker/auth+worker/auth+web приймалися guards; web/worker table ownership теж. Real-PG web table owner бачить і змінює чужий synthetic row | S16-12: mixed runtime memberships і table-owner chain відхиляються. Misconfiguration bypass, не звичайна user privilege escalation; 15 нових real-PG cases |
| R7 | Попередній security review має непідтверджену ротацію розкритого ключа | Операційний gate з docs/security-review-2026-11-07.md; не закривати кодом або без перевірки ротації |

У read-only перевірці auth/accounts/billing не знайдено нового обходу owner,
CSRF, paid guard чи виконуваного dynamic DOM sink. Це обмежений висновок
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
