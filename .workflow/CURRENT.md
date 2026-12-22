# S09-03 — done · 2026-12-22

Команди паузи, продовження і перевірки часу працюють у межах сесії учня. Міграція 0041 після зайнятої 0026. Сервер фіксує початок і кінець кожного активного відрізка. Починаючи з п’яти хвилин без звірки, check або pause повертають 409 time_confirmation_required із проміжком у мілісекундах. Перша відповідь фіксує межу. Повтор не додає час очікування. Явний вибір include або exclude відкриває новий відрізок. Цей поріг є робочим рішенням для клієнта S09-07. Виконання вправ у кабінеті ще не відкрито.

Докази у `.workflow/evidence/S09-03.json`. База 1d3eea1.
Наступне — S09-04. Завершувати заняття й створювати звіт в одній транзакції з перевіркою часу та всіх результатів.

## Попередній checkpoint

# S09-02 — done · 2026-12-22

Сервер приймає результат підходу або пропуск. Повтор ідентичного PUT не збільшує лічильники. Збереження перевіряє власника, оплату, версію запису й ціль та підвищує версію даних заняття і контексту плану. Створення за expected_revision=0, потім версія підходу. Чинний контракт completed|skipped. Дробова вага передається текстом. Міграція 0040 замість зайнятої 0025, підключено маршрут і реєстр, актуалізовано дві точні перевірки head.

Докази у `.workflow/evidence/S09-02.json`. База d6629825.
Наступне — S09-03 — відокремити паузу від відпочинку й обробити перерву у зв’язку.

## Попередній checkpoint

# S09-01 — done · 2026-12-22

Серверний початок заняття з перевіркою ролі учня, власника, оплати і ревізії. Повтор відкриває ту саму сесію. Дві одночасні спроби не створюють два заняття. Вправи, одиниці, цілі й тексти зафіксовано без адрес медіа. Для реєстрації додано router, імпорти й перевірки схеми. Міграція 0039 після 0038, старий номер 0024 вже зайнятий.

Докази у `.workflow/evidence/S09-01.json`. База 216b2a27.
Наступне — S09-02 — збереження фактичного підходу й явного пропуску.

## Попередній checkpoint

# S08-06 — done · 2026-12-22

У кабінеті учень бачить найближче або розпочате заняття, план і точну версію вправ. Читання власних /api/me/plan та /api/me/calendar (1–42 дні) під RLS без автозапису. Старт вимкнено до реалізації журналу. Додано окремий стиль, маршрути, інтеграційні тести й виправлено перемикання мови посилань на трьох пов’язаних сторінках.

Докази у `.workflow/evidence/S08-06.json`. База 0481b993.
Наступне — S09-01 — атомарний старт заняття з фіксацією вправ і цілей.

## Попередній checkpoint

# S08-05 — done · 2026-12-22

Тренер відкриває призначення з каталогу, вибирає учня та опубліковану версію, звіряє дати, корегує дні, бачить скасування і підтверджує. Додано реєстрацію HTML у programs/routes.py, навігацію member/programs.html, окремі стилі, fixture та інтеграційний тест захисту сторінки.

Докази у `.workflow/evidence/S08-05.json`. База 1b7c9e66.
Наступне — S08-06 — показати наступне реальне заняття у кабінеті учня.

## Попередній checkpoint

# S08-04a — done · 2026-12-22

Тренер може побачити й підтвердити календар опублікованої версії. Зберігаємо тижні від неділі та змінюємо тільки заплановані основні заняття від дати заміни. Чинні доступ та оплату перевіряємо в кожній команді. Локальні dev і test оновлені до 0038.

Докази у `.workflow/evidence/S08-04a.json`. База 7b3f9ff1.
Наступне — S08-05 — форма тренера для перегляду та підтвердження календаря.

## Попередній checkpoint

# S05-11 — done · 2026-12-22

Вибір рівня у «Програмах» з пошуком обраної теми в опублікованому каталозі. Назви узгоджені з головною і 12 двомовними чернетками, у них 36 занять і 41 вправа. Схема й правила доступу незмінні.

Докази у `.workflow/evidence/S05-11.json`. База e574f11d.
Наступне — S08-04a — потрібна серверна команда перегляду й підтвердження календаря тренером перед S08-05.

## Попередній checkpoint

# S05-10 — done · 2026-12-22

Вибрано «Маршрут». Чотири рівні окремо від чотирьох форматів супроводу. Сторінки школи, тарифів та підписки, автономний приклад і пояснення цін. Локальні матеріали курсу залишаються приватними.

Докази у `.workflow/evidence/S05-10.json`. База 2ad9182c.
Наступне — S05-11 — чернетки програм за чотирма рівнями та вибір у кабінеті. Далі календар тренера перед S08-05.

## Попередній checkpoint

# S08-04 — done · 2026-12-22

Внутрішня команда для конкретного заняття в календарі. Перевіряє власника, оплату, опубліковане джерело, дату тижня, ключ повтору і тип програми. Додаткове заняття можна записати без окремого призначення. Обидві локальні схеми на 0037.

Докази у `.workflow/evidence/S08-04.json`. База 04ba5c7c.
Наступне — Поточний пріоритет власника — S05-10, чотири рівні, пакети і дизайн «Маршрут». Далі серверний календар тренера перед S08-05.

## Попередній checkpoint

# S08-03 — done · 2026-12-22

Тренувальні тижні від місцевої неділі до наступної мають незмінні межі UTC, часовий пояс і ціль з анкети. Перевірено весняний, осінній і подвійний початок доби, відсутність перетинів, ізоляцію та одночасне створення. Локальні бази dev і test на 0036.

Докази у `.workflow/evidence/S08-03.json`. База e52abc83.
Наступне — S08-04 — конкретні заняття календаря.

## Попередній checkpoint

# S08-02 — done · 2026-12-22

Тренер може призначити своєму клієнту з активним Pro/Pro+ одну спільну опубліковану програму. Заміна перевіряє план, ревізію та попередника й зберігає історію. Реалізовано POST у coach_routes з вимкненими за замовчуванням training_write та weekly_human_review. Схеми dev та test перевірено на 0035.

Докази у `.workflow/evidence/S08-02.json`. База 487889bb.
Наступне — S08-03 — межі тижнів і планові хвилини.

## Попередній checkpoint

# S08-01 — done · 2026-12-22

Єдиний активний або призупинений особистий план. Міграція 0034, бо історичний номер 0020 вже зайнятий. Нові ORM та перевірка ізоляції, актуалізовано дві перевірки номера head. Беремо режим із серверних прав та стану готовності, підтверджуємо під блокуванням. Нових HTTP дій немає.

Докази у `.workflow/evidence/S08-01.json`. База 82132c1f.
Наступне — S08-02 — призначення тренером опублікованої програми.

## Попередній checkpoint

# S07-09 — done · 2026-12-22

Спільний конструктор для учасника й тренера. Перехід з кабінету, копіювання програм і нові версії, блоки, вправи, підказки та цілі, перевірка й публікація. У читанні дерева додано available для закріпленої вправи. Нового API та міграцій немає. Чернетка завантажується із БД після кожної зміни. Вхід і права запису перевіряє сервер.

Докази у `.workflow/evidence/S07-09.json`. База c982910c.
Наступне — S08-01 — один поточний план на учасника.

## Попередній checkpoint

# S05-09 — done · 2026-12-22

На прохання власника залишено лише фото Івана. Головна та каталог завантажують два локальні оригінали з підписом фотографа. У Focus й у вікні техніки використано кадр з розбору на блоках. Обидві офлайн-версії й пакет для перегляду оновлено окремо від Git.

Докази у `.workflow/evidence/S05-09.json`. База 7cdc4f5d.
Наступне — S07-09 — спільний конструктор програм.

## Попередній checkpoint

# S07-08 — done · 2026-12-22

Захищений каталог і власні програми на /programs. У 0033 лише представлення даних з фільтром доступу, RLS і прямі права не розширені. Маршрути, дві перевірки актуальної міграції, ізольовані стилі та скрипт, тести PostgreSQL і Playwright. Вправи з поясненнями працюють без відео. Вихід на сторінку з кабінету та редагування передбачено в S07-09.

Докази у `.workflow/evidence/S07-08.json`. База 7aa6677b.
Наступне — S07-09 — спільний конструктор програм і перехід до каталогу.

## Попередній checkpoint

# S07-07 — done · 2026-12-22

Нова редакція та приватна копія отримують власні ідентифікатори й зберігають джерело. Чинна 0025 забороняє вебролі записувати source_program_version_id, створювати версію 2 або читати чужі програми. Додано лише вузьку функцію в міграції 0032 без змін таблиць, RLS і прямих прав на дані, реєстрацію в маршрутах та дві перевірки актуальної версії схеми.

Докази у `.workflow/evidence/S07-07.json`. База e7f13d68.
Наступне — S07-08 — каталог програм і перегляд доступних версій.

## Попередній checkpoint

# S14-02 — done · 2026-12-22

Внутрішня перевірка доступу до конкретної версії матеріалу. Можливість переглянути посилання не відкриває ШІ доступу. Обробник отримує тільки ідентифікатори після перевірки власника і дозволу, усі зовнішні підключення вимкнено.

Докази у `.workflow/evidence/S14-02.json`. База 9105f722.
Наступне — S07-07 — копії для наступних версій програми. S14-03 — окрема черга аналізу.

## Попередній checkpoint

# S01-08 — done · 2026-12-22

Локальні dev/test входять через три окремі облікові записи служб у кожному профілі. Звірено ревізію 0031, моделі й права. Запуск із Supabase та поштою описаний у docs/toolchain.md. У тестовому середовищі пройшли реєстрація, код з пошти, сесія, звірка профілю та відмова після виходу. Конфігурація залишається в ігнорованих приватних файлах.

Докази у `.workflow/evidence/S01-08.json`. База 95cc1d59.
Наступне — S14-02 — перевірка доступу до матеріалів. S07-07 — похідна чернетка з опублікованої програми.

## Попередній checkpoint

# S13-07 — done · 2026-12-22

Сервер обирає режим ведення за чинною підпискою та доступністю функцій. Перевіряє зв’язок тренера з учнем, для старої пропозиції Plus повторно перевіряє власника, ревізію, політику й незмінний ідентифікатор дозволу. У billing/entitlements.py окремо позначено читання власного опублікованого відгуку і зчитування часу разом із версією підписки. Реальне застосування змін плану залишається в наступних задачах.

Докази у `.workflow/evidence/S13-07.json`. База d7444664.
Наступне — S01-08 — перевірити окремі службові логіни dev/test. S07-07 та S14-02 наступні незалежні завдання.

## Попередній checkpoint

# S14-01 — done · 2026-12-21

Внутрішні перевірки згоди на персоналізацію й навчання моделі окремі. Приватні нотатки потребують додаткового opt-in і окремого дозволу тренера. Відкликання зберігає історію, старе рішення неможливо повторно активувати. У 0031 додано прапорець private_notes і стабільний decision_id, моделі зареєстровано для Alembic та звірки схем. Персональний аналіз відповідає personalization у schema_v4. Сервіс не надсилає матеріали провайдерам.

Докази у `.workflow/evidence/S14-01.json`. База d6d35114.
Наступне — S13-07 — зміна прав ведення плану. S01-08 — локальні облікові записи служб. S14-02 — перевірка доступу до медіа.

## Попередній checkpoint

# S07-06 — done · 2026-12-21

Атомарна публікація з перевіркою власника, підписки, версії та структури, збереженням назви і захистом від повторних змін. Міграція 0030 після 0029, актуальні перевірки head, відповідний індекс джерел у prescriptions.py, реєстрація маршруту. Після локального переходу 0025 → 0029 → 0030 для test і порожня схема → 0029 → 0030 для dev обидві бази звірено із моделями та правами.

Докази у `.workflow/evidence/S07-06.json`. База d9ff07ba.
Наступне — S14-01 — окремі дозволи на обробку, S13-07 — зміна прав на ведення плану. S07-07 доступна незалежно.

## Попередній checkpoint

# S07-05 — done · 2026-12-21

Заміна цільових підходів у чернетці однією транзакцією. Сторони none, both, left, right відповідають S06-02. Повтори та мілісекунди цілі, вага у десяткових кілограмах. Редагування сторони потребує очищення попередніх цілей. Окремий захист у prescriptions.py, міграція 0029, актуальні тести head, реєстрація в маршрутах, ORM та перевірках ізоляції.

Докази у `.workflow/evidence/S07-05.json`. База eb1d2099.
Наступне — S07-06 — публікація та захист повної програми.

## Попередній checkpoint

# S07-04 — done · 2026-12-21

Вправа у блоці зберігає конкретну опубліковану версію. Нові призначення беруться з чинного каталогу. Архівація не підміняє старий запис, копії URL не створюються. Міграція 0028, складені ключі, реєстрація ORM та HTTP, актуальні тести head. У service.py повторно перевіряємо права після очікування на блокування.

Докази у `.workflow/evidence/S07-04.json`. База f8bd3be7.
Наступне — S07-05 — цільові підходи та відпочинок.

## Попередній checkpoint

# S07-03 — done · 2026-12-21

Додавання та редагування блоків заняття. Порядок задається в межах заняття, складений ключ звіряє точну версію програми. Для будь-якого запису діє захист опублікованого дерева. Міграція 0027, реєстрація в маршрутах, ORM та перевірках ізоляції, обидва тести head.

Докази у `.workflow/evidence/S07-03.json`. База 32dafba4.
Наступне — S07-04 — прив’язка опублікованої версії вправи до блоку.

## Попередній checkpoint

# S07-02 — done · 2026-12-21

У чернетці автор додає двомовне заняття в кінець вибраного тижня, явно вказує тривалість і дозвіл на окреме виконання. Зміна порядку приймає повний список одного тижня. Версія програми блокується до завершення всієї зміни. Міграція 0026, спільний захист у service.py, реєстрація маршрутів, ORM, CI та оновлення двох тестів head.

Докази у `.workflow/evidence/S07-02.json`. База f0db381b.
Наступне — S07-03 — розминка, основна частина та інші блоки заняття.

## Попередній checkpoint

# S07-01 — done · 2026-12-21

Приватна програма і перша чернетка створюються атомарно. Учасники чотирьох тарифів редагують власні звичайні програми, каталог і оцінювання створює тільки тренер. За S07-01 обрано regular замість історичного training. Після 0024 наступна міграція 0025, зі змінами в реєстрації, Alembic, обох тестах head і CI перевірці ізоляції.

Докази у `.workflow/evidence/S07-01.json`. База 885d7244.
Наступне — S07-02 — структура та порядок занять у чернетці.

## Попередній checkpoint

# S06-06 — done · 2026-12-21

Валідація версійованих позначок і посилань на обмеження за одиницями вправи. Публікація зберігає явне unknown, без вигаданих значень чи дозволу автоматично поєднувати навантаження. Підключення в publishing.py не змінює API, інтерфейс або БД.

Докази у `.workflow/evidence/S06-06.json`. База 1b10dddd.
Наступне — S07-01 — власник програми та перша чернетка.

## Попередній checkpoint

# S06-07 — done · 2026-12-21

У версії вправи фіксується окремо дозволений студійний приклад. Без схвалення або після його відкликання клієнт бачить інструкцію без посилання. Міграція 0024 додає приватні дозволи і незмінну прив’язку, оновлено ORM, CI, контракт читання, пояснення в редакторі та довідник зйомок.

Докази у `.workflow/evidence/S06-07.json`. База 073f0a44.
Наступне — S06-06 версійні відомості про навантаження.

## Попередній checkpoint

# S06-05 — done · 2026-12-21

Двомовний редактор тренера на /coach/exercises і /coach/exercises/{id}/edit. Збереження чернетки, окреме підтвердження публікації, повторне відкриття, збереження тексту після помилки. Додано перевірку доступу до сторінок, локальну Jinja-фікстуру, стилі й підтримку повторного створення. Міграція 0023 дозволяє запис лише наявного поля draft_demo_url з чинною RLS.

Докази у `.workflow/evidence/S06-05.json`. База 8c231c08.
Наступне — S06-07 демонстрація, прив’язана до версії вправи.

## Попередній checkpoint

# S06-04 — done · 2026-12-21

Пошук опублікованих вправ за назвою й категорією, стабільна навігація сторінками та читання конкретної версії українською й англійською. Роль вебсервера не має доступу до чужих чернеток. Для цього додано лише захищене представлення 0022, без нових таблиць чи колонок. Підключено API й інтеграційні тести, оновлено дві перевірки актуальної версії схеми.

Докази у `.workflow/evidence/S06-04.json`. База e98e965c.
Наступне — S06-05 редактор вправ для тренера.

## Попередній checkpoint

# S06-03 — done · 2026-12-21

Тренер може опублікувати окрему незмінну версію вправи зі знімком інструкцій, підказок і категорій. Кожну редакцію можна опублікувати лише раз. Міграція 0021 після 0020, реєстрація ORM, HTTP, тестів поточної версії та CI. Невідоме навантаження позначено явно.

Докази у `.workflow/evidence/S06-03.json`. База ea315417.
Наступне — S06-04 доступ до опублікованого каталогу.

## Попередній checkpoint

# S06-02 — done · 2026-12-21

Додано перевірку результатів для повторів, тривалості й повторів з вагою. Час у цілих мілісекундах, маса в десяткових кілограмах. Режими сторін none, bilateral та per_side відповідають none, both та left/right. У чернетках використовується спільний тип TrackingKind.

Докази у `.workflow/evidence/S06-02.json`. База f98a7bc9.
Наступне — S06-03 незмінні версії вправ.

## Попередній checkpoint

# S06-01 — done · 2026-12-21

Тренер може створити, прочитати й оновити власну двомовну чернетку вправи. Чужі дані закриті на рівні сервісу й БД. Міграція 0020 йде за 0019. Оновлено реєстрацію маршрутів, ORM, CI, очікувану версію схеми й точний перелік дозволених методів тренера.

Докази у `.workflow/evidence/S06-01.json`. База 3ae6d212.
Наступне — S06-02 спосіб запису результатів вправ.

## Попередній checkpoint

# owner-selective-loading · Точний тест порога 500 мс · 2026-12-21

На базі 1f677e1 у Playwright зупинено тестовий годинник перед запуском таймера.
Усі 17 сценаріїв індикатора пройшли, межа 499/500 мс перевірена ще 5 разів.
Застосунок і дизайн без змін. Докази в .workflow/evidence/selective-loading.json.
Далі S06-01.

## Попередній checkpoint

# S05-07 — done · 2026-12-21

Повторні локальні команди зв’язано з користувачем, операцією, ключем та хешем даних. Перед повтором перевіряються поточні права. Результат зберігається разом зі зміною. Для підключення додано обробку HTTP 409, реєстрацію ORM, CI та оновлення двох перевірок версії схеми. Міграція 0019 йде після 0018 замість зайнятої 0011.

Докази у `.workflow/evidence/S05-07.json`. База 802576ad.
Наступне — S06-01 чернетки вправ. Окремо виправити тест індикатора завантаження.

## Попередній checkpoint

# S05-05 · Перевірка строків підписки · 2026-12-21

На базі a87adc6 під час прогону S05-07 виявили розбіжність тестових годинників PostgreSQL і Python.
У тесті використано абсолютні UTC-мітки як у провайдера й додано перевірки майбутнього та завершеного періоду.
58 перевірок пройшли. Політика доступу не змінилась. Докази в .workflow/evidence/S05-05.json.
Далі завершуємо S05-07.

## Попередній checkpoint

# S05-06 — done · 2026-12-21

Додано GET /api/coach/clients і /api/coach/clients/{id}, лише ID та ім’я і прізвище за чинним зв’язком. Міграція 0018 з окремим представленням зберігає ізоляцію профілю. Право надає лише оператор. Реєстрація шляхів, ORM, тестів у CI та перевірки актуальної версії БД включені в обсяг.

Докази у `.workflow/evidence/S05-06.json`. База e1f60155.
Наступне — S05-07 захист від повторних команд.

## Попередній checkpoint

# S05-08 · Уточнення ілюстрації за вказівками власника · 2026-12-21

Замінено тільки зображення на головній сторінці. Перевірено кисті при збільшенні,
12 варіантів головної й 13 тестів Chromium. Зміни після e494591.
Наступне — S05-06, доступ тренера до пов’язаних профілів.

# S06-09 — done · 2026-12-21

Створено редакційний пакет для 12 програм і 36 занять, 23 двомовні вправи зі сценаріями зйомок. Окремий PDF у private-evidence/s05/Guide.pdf. Немає призначень чи публікації.

Докази у `.workflow/evidence/S06-09.json`. База 15fb326b.
Наступне — Застосувати уточнення до головного зображення S05-08 і перейти до S05-06.

## Попередній checkpoint

# S05-08 — done · 2026-12-21

Головна, приклад розбору тренера, порівняння чотирьох тарифів українською й англійською. Додано локальний стиль тільки для двох сторінок та згенеровану ілюстрацію. Ілюстрація не є уроком або відгуком.

Докази у `.workflow/evidence/S05-08.json`. База cabc968a.
Наступне — Підготовка структурованих чернеток програм і переліку зйомок, потім S05-06.

## Попередній checkpoint

# S05-05 — done · 2026-12-21

Уніфіковано перевірку сесії для accounts/billing, право тренера, власника і тарифу. Публічне меню більше не вважає наявність cookie доказом входу. Для цього підключено чинні routes і обробку помилок. Нових публічних API немає.

Докази у `.workflow/evidence/S05-05.json`. База d1f16c68.
Наступне — S05-08 публічна сторінка і тарифи.

## Попередній checkpoint

# S14-00 — blocked · 2026-12-21

env_blocked. Відсутній погоджений manifest для оцінювання стійки, критерії, цільове середовище й бюджет LLM. Користувацькі зміни у картці не включено. Приватні відео не оброблялися.

Докази у `.workflow/evidence/S14-00.json`. База c80f9bd6.
Наступне — S05-05. Для S14-00 відновити роботу після появи дозволених вхідних даних.

## Попередній checkpoint

# S16-09 — done · 2026-12-21

Перевірено залежності пілота та додано S16-14 для перевірки прав учасника. Усі попередні умови збережені. Продажі й зовнішній запуск закриті.

Докази у `.workflow/evidence/S16-09.json`. База 60fd8848.
Наступне — S14-00 перевірка передумов, S05-05 доступ.

## Попередній checkpoint

# S16-13: локальний security audit завершено — 2026-12-12

Закриті відтворені R1–R6 у чинному auth/accounts/billing runtime:
HTTP admission/body deadline, timezone cache, refresh polling budget,
mixed/table-owner role rejection, portal quota й checkout claim/fencing.
S16-13 RED:4provider chainsvs1, portal8×200vs3allowed. GREEN: billing+
migrations/entitlement196; підсумковий server suite720passed безskips,
1existingStarlettewarning. Full suite потребує --import-mode=importlib
через однакові basenames різних suites. Ruff/format/mypy clean, review clean.

Full command у `.workflow/evidence/S16-13.json`; audit/gates:
`docs/security-capacity-2026-12-12.md`. Additive0017 перевірено тільки на
локальній test boundary. No hosted calls/live payments/deploy/UI changes.
S02-07 `62d29aa`, S16-10 `a04e993`, S16-11 `9d03032`, S16-12 `9ab6e5c` pushed.
S16-13 commit/push pending при записі; власний SHA повідомляється після commit.

1000 ASGI slow-body probe не доводить production1000student throughput.
Перед запуском відкриті edge/proxy/DB budgets, metrics/readiness/worker backlog,
retention, staging load/provider gates. R7 key rotation НЕ виконана: потрібен
перевірений transition mechanism для auth ciphertext ТА retained encrypted
webhook payloads; простий logout+env replacement тепер недостатній.

Owner U1–U6 walkthrough results pending; документ:
`docs/research/studio-user-validation.md`. Наступний крок із власником —
розібрати результати проходження; не позначати S02-08 проведеним і не
надсилати запрошення самостійно. Старі Todo Tree/tools/roadmap.py/analysis/
S14-00 edits лишилися поза комітами. Відомих невиправлених defects у нових
локальних змінах немає; external/операційні gates не маскувати як passed.

## Попередній checkpoint

# S16-12: runtime role isolation — 2026-12-12

Закрито5 підтверджених misconfiguration gaps: web+worker, auth+worker/web,
web/worker individual-table ownership. RED5failed10passed → affected42passed.
Guards відхиляють чужі runtime memberships і table-owner chains; narrow
roles працюють. NOLOGIN test roles/grants/ownership/data повністю rollback.
Це не HTTP privilege escalation звичайного учня. Lint/format/mypy clean,
read-only review clean. Evidence `.workflow/evidence/S16-12.json`.
Commit/push pending при записі; попередня S16-11 `9d03032` pushed.
Наступне: S16-13 billing provider budgets/lease/fencing. Потім підсумок
security audit та решта deployment/key-rotation/1000-capacity gates.
Owner U1–U6 walkthrough results pending; сторонні edits не включені.

## Попередній checkpoint

# S16-11: refresh polling budget — 2026-12-12

Real-PG RED: три waiters по68transactions/6s. GREEN: ≤14 на кожен,
bounded exponential backoff+jitter, authoritative lease/fencing й final
revocation recheck збережені. Refresh suite21passed + CLI PATH env error;
із PATH до .local-tools/supabase-cli/node_modules/@supabase/cli-darwin-arm64/bin
повтор заблокованого real-local-Supabase тесту1passed. Разом22 без skips.
Auth quota/provider regressions72passed; lint/format/mypy clean, review clean.
Evidence `.workflow/evidence/S16-11.json`. Commit/push pending при записі.
Попередня S16-10 `a04e993` pushed. Наступні R4/R5 billing amplification і
R6 role isolation; owner walkthrough досі pending. Deployment1000capacity,
key rotation і майбутній training runtime не оголошувати перевіреними.

## Попередній checkpoint

# S16-10: HTTP resource limits — 2026-12-12

Закрито slow-body/unbounded admission і повторне timezone filesystem scanning.
64 active requests/app/process; 10 s total body deadline; 408/503 safe errors;
health/live доступний; cancellation-safe DB worker утримує слот до завершення.
RED8 → GREEN10; affected auth/contracts/unit293, real-PG profile5 passed;
ruff/format/mypy/roadmap valid178; read-only review clean.

Dependency audit: Python44/npm3,0 known advisories, locks unchanged.
Ізольована DB доступна через DOCKER_HOST=unix://$HOME/.colima/studio-s01/docker.sock;
перший socket blocker усунуто без reset/start/provision. Дані synthetic.
Evidence: `.workflow/evidence/S16-10.json`; audit: `docs/security-capacity-2026-12-12.md`.
Commit/push pending при записі. Попередній S02-07 `62d29aa` pushed.

Доручення security audit триває: наступні обмежені картки R3 refresh polling,
R4/R5 billing provider amplification, R6 narrow-role configuration. Production
1000-student capacity й key rotation R7 не підтверджені; live calls не було.
Owner U1–U6 feedback pending; usability tasks готові, S02-08 не проведено.
Старі Todo Tree/tools/roadmap.py/analysis/S14-00 зміни поза карткою.

## Попередній checkpoint

# S02-07: завдання для проходження підготовлено — 2026-12-12

Власник погодив підготовку й сам пройде U1–U6. Документ:
`docs/research/studio-user-validation.md`; власникові передано посилання й
формат відгуку. Результати ще не отримані; це не 5 незалежних usability-сесій.
Протокол фіксує 10 інтерв’ю / 5 usability, сегменти, нейтральні завдання,
згоду, знаменники, відмови, stop criteria й порожній журнал. Запрошень немає.

Validator RED missing_protocol → GREEN; 4 mutation-перевірки, lint/format
та roadmap validation пройдені. Read-only review: уточнено обидва допустимі
сценарії U5 без відео, решта без зауважень. UI/runtime не змінено.
Evidence: `.workflow/evidence/S02-07.json`. Commit/push pending при записі;
власний SHA повідомляється після commit. Попередній S02-09: `a6f3472` pushed.

Нове доручення: знайти й виправити вразливості з урахуванням 1000 одночасних
учнів. Read-only розвідка підтвердила відсутність body deadline/admission
та повторне дороге timezone enumeration до auth. Наступний крок — окрема
картка виправлення, RED/GREEN й подальший аудит auth/billing/RLS/concurrency.
1000 ASGI pending-body probes не є доказом production capacity. Hosted
load/rotation/deploy не виконувалися. S02-08 залишається непроведеним.

## Попередній checkpoint

# S02-09: погоджений Cinema в інтерактивному Focus — 2026-12-12

Після «Краще. Давай далі» перенесено Cinema description-v4 у чинний preview:
http://127.0.0.1:8765/_previews/training-flow/index.html?mode=focus

Одна центральна картка: медіа → окремий опис → результат. Компактні
Вправа/Підхід/Ціль з доступними повними назвами; план/дії згорнуті.
Прямокутний rest, circle mm:ss, blur/dim, тональні green +30 / red skip
в один ряд, touch-зони 48 px. Видиму підказку згортання прибрано;
Escape/backdrop, pause, draft/reload та чесні факти збережені.

RED→GREEN: відсутня Cinema-композиція; окремо перенос 02 / 02 на 320 UA.
GREEN: 14 state tests, Cinema matrix, Focus browser, історичний browser-check;
roadmap valid 177 і 16 tooling tests, попередні states/gates збережені.
Особистий visual review 120 станів (1440/390/320, UA/EN, dark/light),
після фінальної CSS-правки повторно всі 12 rest-екранів. Без overflow/JS errors;
незалежне review clean. Evidence: `.workflow/evidence/S02-09.json`;
контракт: `docs/design/cinema-focus.md`.

Фото — згенерований Figma-постер лише вільної стійки, видиме демопозначення;
інші вправи — SVG. Це synthetic preview, без реальних AI/API/uploads,
серверного збереження або затвердження тренером. Safari/фізичні пристрої
не перевірені. Production/shared CSS/БД та старі сім варіантів збережені.
Старі Todo Tree/tools/roadmap.py/analysis/S14-00 зміни не входять у картку.
Commit/push pending під час запису checkpoint; фактичний SHA — після commit.

Наступна картка: S02-07 — протокол usability для погодженої композиції.
Не вважати попит чи зручність перевіреними на людях; запрошення не надсилати.

## Попередній checkpoint

# S02-06: Focus-прототип перевірено — 2026-12-11

Після погодження напряму roadmap оновлено комітом `9791ab7` (S00-10):
9 нових карток, 176 разом; старі states/gates і backend dependencies збережено.
S02-06 виконано в чинному `tools/previews/training-flow/`, режим `?mode=focus`.
Локальний перегляд: http://127.0.0.1:8765/_previews/training-flow/index.html?mode=focus

Один екран практики, одна головна дія; plan/actions розгортаються.
Rest popup із затемненням і круговим mm:ss, зелена +30 секунд першою,
червона Пропустити другою. Touch/Escape collapse без skip; pause/leave/
resume/reload зберігають чернетку та залишок. Звіт одразу пояснює next-step.
Попередні 7 концептів та їх стан збережені окремо.

Перевірки: RED→GREEN 14 state tests, Focus browser і попередній browser-check.
144 screenshot-стани:138 Focus +6 gallery; особистий огляд усіх138 Focus,
додаткових10 error/open-state та12 фінальних top/note gallery screenshots.
1440/390/320, UA/EN, dark/light; overflow/JS errors0. Read-only review:
виправлено фокус після завершення згорнутого таймера й broken archive link.
Evidence: `.workflow/evidence/S02-06.json`; деталі/команди/межі у preview README.

Це synthetic локальний прототип: real AI/API/uploads/coach review не підключені.
Safari, реальні телефони й системна клавіатура не перевірені. Product runtime,
спільний CSS та БД не змінено. Старі Todo Tree/analysis/S14-00 зміни не staged.
S02-06 commit/push pending на цьому checkpoint; власний SHA — після commit.

Наступна картка: S02-07 — підготувати протокол перевірки з користувачами.
Не надсилати запрошення та не вважати usability/попит підтвердженими.
Runtime-перенесення — S08-06/S09-07/S10-09 після API; запуск пілота —
після S16-09 dependency audit і чинних gates.

## Попередній checkpoint

# S00-10: погоджений напрям внесено в roadmap — 2026-12-11

Власник доручив скоригувати roadmap і почати. Зареєстровано 9 нових
карток (176 разом), перша реалізація — S02-06 Focus-прототип. S08-06,
S09-07, S10-09 отримали його контракт; реальна dashboard history/review
підключається лише після появи API. Старі167states/gates/completed
визначення й backend dependencies збережені. Runtime/БД не змінено.

Перевірки: roadmap valid176, 22 tooling tests, preservation/card/index/
selector audit, scoped diff check. Незалежний read-only review clean
після виправлення future-data acceptance. Evidence S00-10.json.
Раніше підготовлені research/plan включені як підстава; Todo Tree,
analysis previews і локальне уточнення S14-00 не включені в commit.
Commit/push pending на цьому checkpoint; SHA повідомляється після commit.

Наступний крок: S02-06 — один Focus у чинному training-flow preview,
RED/GREEN, 1440/390/320 UA/EN dark/light, особистий visual review.
Popup rest: green +30 секунд first, red Пропустити second; pause/leave/
resume, факти й report nextstep. Лише synthetic state, без real AI/API.

## Попередній checkpoint

# Дослідження продукту й запропонований напрям — 2026-12-11

За дорученням власника виконано глибокий аналіз ринку, форумів, Studio UI
та roadmap. Результати: `docs/research/2026-12-11-product-strategy.md`
і `docs/plans/2026-12-11-product-direction.md`. 10 основних конкурентів,
6 UX-референсів, 14 Reddit-тредів, офіційні джерела й видимі store reviews.
Якісні сигнали відділені від маркетингу та гіпотез; реальних інтерв'ю,
cohort, оплат, AI benchmarks або публікацій не було.

Рекомендація для рішення: спеціалізований навчальний шлях стійки,
один послідовний UI й перевірка попиту паралельно з backend.
Сегмент, нове меню, delivery-зріз і пороги досліджень ще не затверджені.
Вимога власника до rest зафіксована: popup, затемнення, круговий countdown,
перша зелена «+30 секунд», друга червона «Пропустити».

Локальний UX-аудит: 8 екранів/станів, 1440/390 px dark/light UA;
32 screenshots, 4 контактні аркуші, окремі повні сторінки. Це не повна
UI acceptance: 320/EN/реальні пристрої/авторизований профіль не перевірені.
Read-only review плану: виправлені touch-доступ до паузи під час rest
та вихід до огляду зі збереженням paused-session; зауваження закриті
на рівні специфікації. Поведінка потребує перевірки після реалізації.

Runtime, task states, тарифи, gates, hosted БД незмінні цим дослідженням.
Commit/push не виконано. Evidence: `.workflow/evidence/product-study-2026-12-11.json`.
Наступний рекомендований дизайн-крок після рішення про напрям — один
інтерактивний сценарій із новим rest і зрозумілим report, потім usability.
Чинний selector окремо показує S14-00; цей план не запускає його автоматично.

## Попередній checkpoint

# Сім локальних концептів тренувального циклу — 2026-11-24

Виконано погоджений prototype plan у `tools/previews/training-flow/`:
7 композицій, gallery, програма → focus workout → домашка → звіт →
наступне заняття. Поточні токени Studio, dark/light, UA/EN; тільки synthetic
sessionStorage. Product runtime/БД/API/AI не змінено; roadmap task states
не закриваються цим макетом. Попередні 5 макетів аналізу збережено.

Перевірки: 8 state tests; browser-check full/partial, pause/reload,
attach/retry/no-video, next exercise, keyboard та gallery isolation;
візуальний огляд 1440/390 dark/light і додатково 320 EN. Виправлені
review зауваження та mobile CSS collision; повторний read-only review clean.
Деталі й обмеження: tools/previews/training-flow/README.md.
Артефакти: gitignored private-evidence/training-flow/.

Результат локальний, commit/push не виконувалися. Наступний крок — вибір
композиції власником, потім погоджена UI-картка. Це не дозвіл змінити
production меню, виконати hosted migrations чи передавати відео AI.

## Попередній checkpoint

# AI-roadmap і навчання власника — 2026-11-24

S00-09: погоджений план внесено у чинний roadmap. Додано 20 майбутніх
карток + документаційну S00-09 (167 загалом), 8 уточнень dependencies
лише до todo. Попередні 146 task states, completed definitions і gates
збережено. Функції AI ще не реалізовані; runtime/БД/UI/lockfiles незмінні.

Контракт: docs/ai-coaching.md. Мінімальний стек, SQL retrieval без vectors,
один CV/LLM кандидат; поетапні uploads → metrics → knowledge/report →
adaptation. Private files окремо від typed DB facts, без raw video/SQL для
LLM. Відомі номери майбутніх міграцій не резервуються: фактичний head
перевіряється перед DB-карткою; застосовані файли не переписувати.

Власник навчається Python з основ: docs/learning/README.md і перше завдання
docs/learning/01-duration.md. Самостійний файл learning/duration.py ще не
створений. Агент дає підказки/review, не пише відповідь замість власника;
навчальний код не використовується у runtime до перевірки.

Перевірки: roadmap validate 167, 16 selector/validator tests, JSON/card
consistency, preservation/reachability/link audit, lesson harness і diff check.
Read-only review знайшов missing rules/lifecycle prerequisites; додані
S14-18→S11-01 та S14-19→S10-14, audit RED→GREEN. Невирішених зауважень немає.
Evidence: .workflow/evidence/S00-09.json. База ad45059; SHA цього commit
повідомляється після створення, push pending_at_commit.

Наступний крок: S14-00 — дозволений evaluation manifest та відтворювані
перевірки CV/LLM. Actual dataset/модель/якість/вартість ще не перевірені.
За відсутності потрібних входів — env_blocked, потім незалежна ready
картка S05-05; не вигадувати benchmarks чи анатомічні нормативи.
Hosted0011–0016, реальні дані клієнтів, live charges/deploy не дозволені
цим документаційним checkpoint; чинні owner gates залишаються.

## Попередній checkpoint

# Superpowers + Firecrawl підключені — 2026-11-23

S00-08: 15 Superpowers +13 Firecrawl skills встановлені у project .agents/skills;
Codex skills/list підтвердив all enabled/no errors. CLI1.30.0 у .local-tools,
project MCP у .codex/config.toml; exact upstream refs у tools/agent-integrations.json.
Firecrawl browser login підтверджено власником; CLI і authenticated MCP scrape
публічних Stripe docs реально пройдені. Ключ лише в OS credential store0600,
helper не копіює його в Git/config/URL; вивід helper призначений тільки Codex.
6 auth/helper tests, Ruff/mypy, shell syntax, roadmap validate green.
Review знайшов cwd issue — RED/GREEN виправлено; інших зауважень немає.
Вебплагіни та глобальні Codex settings не змінено. UI/БД/runtime не змінено.
Документація: docs/agent-integrations.md; evidence .workflow/evidence/S00-08.json.
Попередній payment-history commit f57c582 запушений. S00-08 commit/push pending
на цьому checkpoint; фактичний SHA повідомляється після commit.

Подальша робота використовує доречні skills і Firecrawl в межах задачі.
Попередній наступний крок Stripe лишається: окреме погодження hosted0011–0016
і narrow worker setup. Без нового доручення не змінювати основну БД/deploy.

## Попередній checkpoint

# Stripe: S13-10 історія платежів — 2026-11-23

Окремі studio.payments та studio.payment_refunds, міграція0016 лише local test.
Платіж: власник, початковий пакет, сума/валюта, Stripe paid_at UTC, test marker;
фінансові факти незмінні. Refund має актуальний статус, сума/зв’язки незмінні.
GET /api/me/payments: owner-only RLS, no-store, bounded cursor; UI не змінено.

272 affected DB/API/SDK/tooling tests passed; Ruff/mypy/roadmap green.
Review без невирішених зауважень після RED/GREEN. Справжні попередні Stripe
test Pro17999/Plus4999 підтверджено у новій таблиці через HTTP replay; новий
test refund100 пройшов actual signed CLI webhook. Повтори без дублікатів.
Деталі й межі: .workflow/evidence/S13-10.json, docs/billing-payment-history.md.
Попередній commit576926a; основний S13-10 commit/push pending на цьому checkpoint.

Наступний крок: окремо погодити hosted0011–0016 і narrow worker configuration,
щоб увімкнути TEST billing в основному застосунку. Cloud allowance0010 незмінний.
Live charges/hosted migrations/deploy не виконані. Тестові listener/server зупинені.
Не переходити до непогоджених roadmap-карток.

## Попередній checkpoint

# Stripe: тестова покупка перевірена — 2026-11-22

Основний commit79a123b успішно запушено в origin/task/execution-v4 разом із06/08/08a/09a.
Documentation follow-up уточнює: окремий DB regression перевіряє повтор projection
від наступної іншої події, не same-event replay після processing. Runtime незмінний.

S13-09 external_verified_test_only: actual Pro decline→paid+active; Plus card trial7d
→Test Clock→paid4999+active; loaded Portal; realCLI signature/duplicates/owner/CSRF
/tamper checks. Final gate statuspassed, no failures, exit0. Both synthetic
subscriptions canceled; localtestservices stopped. Read-only review approved.
Evidence09 і docs/verification/S13-09-external-check.md; screenshots private only.
Попередній09a commit02dfcf8.69DB+22SDK earlier green; browser40+affected regressions08.
G_STRIPE_TEST approved по дозволу власника й actual evidence; це не live/sale.

Наступний конкретний крок: погодити0011–0015 для основної hostedБД і вузький worker
login, потім ввімкнути TEST billing у поточному локальному застосунку. План у
external-check. .env.local зараз безStripe/worker; cloudrunnerallowance0010 незмінний.
Actualcloudhead не перечитували. Жодних livecharges/hostedmigration/deploy немає.
Без нового дозволу не застосовувати міграції до основної БД. S13-07 future readiness
не виконана; не переходити самовільно до інших roadmapетапів поза дорученнямStripe.

## Попередній checkpoint

# Stripe: S13-09a сумісність API — 2026-11-22

Actual TEST Checkout відмовив400: payment_method_types видалений у pinned
2026-11-18.endive. Офіційний allowed_payment_method_types=[card] зберігає card-only.
RED1, GREEN22SDK, Ruff/mypy, independent review approved.
Попередній08a commit a02b672; далі повтор09 real test. Test catalog4 +CLI/Auth готові,
але жодного успішного платежу ще немає. Harness artifacts приватні й не committed.
Live/hosted не змінювалися.

## Попередній checkpoint

# Stripe: S13-08a завершено — 2026-11-22

Nonterminal subscription блокує новий Checkout і заміну projection незалежно
від застарілого period_end. Terminal canceled/incomplete_expired дозволені.
69 real DB billing tests, Ruff/mypy/roadmap green, review approved.
UI08 commit430d308. Наступне09: actual test Checkout/webhook/trial/Portal.
Live/hosted/deploy не виконувалися. Evidence08a містить fixture correction і RED.

## Попередній checkpoint

# Stripe: S13-08 локальний UI завершено — 2026-11-22

Owner-only subscription/status UI, original-key recovery, Portal button, guarded pages.
53 real DB tests;40 browser cases plus final5 affected regressions; prior62 cabinet/profile
checks overlap. Visual desktop/mobile320/390/1440 both themes; evidence S13-08.
Попередній commit b4b0d74 (06); push відкладений до security follow-up.
Наступне: S13-08a блокує нову підписку при nonterminal старій незалежно від period_end.
Потім09: actual test Checkout/signature/trial/Portal. Тестовий API доступний; точних
чотирьох цін немає, потрібен ізольований test catalog. Live/hosted/deploy не виконані.

## Попередній checkpoint

# Stripe: S13-06 завершено — 2026-11-22

Owner-only Billing Portal API: server customer, fixed return URL, CSRF/Origin,
no-store, test-only provider validation. UI button planned with S13-08.
RED4 SDK +1HTTP; GREEN22 gateway +51 regressions +final1 Portal. Review approved.
Попередній commit043a00f запушено. Наступне: S13-08 purchase/status UI.
Локальний MCP OAuth підтверджено:1 sandbox,0 live; вебплагін не встановлено.
Test API key також уже працює: read-only prices.list success;401 більше не blocker.
Actual test payment, trial lifecycle й real Portal ще не пройдені.
Hosted migrations/live/deploy не дозволені й не виконувалися.

## Попередній checkpoint

# Stripe: S13-05 завершено — 2026-11-22

Один trial на акаунт: reservation до мережі, confirmation тільки після
перевірки Stripe, immutable claimed history. Essential/Plus7 днів з карткою;
Pro/Pro+ без trial. Міграція0015 лише локально. Recovery знаходить загублені
Checkout, повертає URL відкритої сесії; ambiguous outcome не звільняє trial.
Negative release захищений від застарілого customer/listing/discovery.
GREEN169 billing/database/onboarding +26 unit/tooling; Ruff/mypy green.
Read-only review approved після RED/GREEN знайдених гонок.
Evidence S13-05; попередній commit cbe313b. UI не змінено цією карткою.
Наступний крок у Stripe scope: S13-06 owner-only Billing Portal.
Реальний test payment очікує stripe login (наявний test key401). Власнику
показано /opt/homebrew/bin/stripe login. Hosted/live не змінювалися.

## Попередній checkpoint

# Stripe: S13-04 завершено — 2026-11-22

Worker повторно читає актуальний Stripe стан після customer lease, без довгої
DB transaction. Atomic projection/attempt/event, lease fencing,5 retries,
власник через локальний customer+durable Checkout; event time не впорядковує права.
Відомі завислі Checkout перевіряються чергою recovery без starvation/budget reset.
Міграція0014 надає subscription writes тільки trusted studio_worker.
GREEN149 до recovery доповнень; фінальні13 reconciliation і25 gateway/tooling,
Ruff/mypy пройшли. Review знайшов nullable invoice й starvation; RED/GREEN
зафіксовано, follow-up approved. Evidence S13-04; попередній commit40c6d67.
Далі S13-05: один trial на акаунт та verified recovery/release.
Зовнішня перевірка чекає stripe login; hosted/live не змінювалися.

## Попередній checkpoint

# Stripe: S13-03 завершено — 2026-11-22

Durable webhook inbox: raw signature/±300s, testmode only, AES-GCM payload,
worker-only RLS, duplicate event-id,200 тільки після commit. Міграція0013.
RED9 absent module; GREEN71 billing/storage/migration tests. Ruff/mypy green;
read-only review approved. Evidence S13-03. S13-02 commit0dddd44 запушено.
Далі S13-04: current-provider-state reconciliation із durable leases.
Зовнішня перевірка очікує stripe login, попередній test key повернув401.

## Попередній checkpoint

# Stripe: S13-02 завершено — 2026-11-22

S13-02: Checkout intent у БД перед мережею; session/Origin/CSRF/completion,
строгі plan/terms DTO, owner-only status, повтор оригінального key, один active
attempt. Інший key при активній спробі →409. Redirect не надає entitlement.
Міграція0012, вузький studio_worker writer; billing вимкнений за замовчуванням.
132 DB/regression green; після review-fix фінальні13 Checkout green (перетин).
112 unit/tooling green. Read-only review approved. Evidence S13-02.
S13-01 commit0aa8207. Далі S13-03 підписаний durable webhook inbox.
Stripe test credential401; очікуємо stripe login від власника, незалежний код триває.
Хмарних міграцій/live платежів немає.

## Попередній checkpoint

# Stripe: S13-01 завершено — 2026-11-22

За дорученням власника Stripe реалізуємо перед наступними roadmap-етапами.
S13-01: pinned SDK17.1.0/API2026-11-18.endive; серверна перевірка цін,
test-only keys/objects, card-only Checkout, 7-day trial eligibility,
10s timeout/без SDK retries; SDK payload logging вимкнено.
RED16 відсутній модуль; review RED1 витік синтетичного маркера. GREEN17,
раніший full unit103 (перетинається), Ruff/mypy/roadmap green. Review approved.
Evidence: `.workflow/evidence/S13-01.json`. Базовий commit043bc31.
Наступний крок у поточному дорученні — S13-02: durable Checkout.

Архів archive/pre-execution-v4 прочитано; старий runtime не відновлювався.
Наявний CLI test key повернув401; власнику показана команда stripe login.
Тестові платежі дозволені, але зовнішній платіж ще не перевірено.
Live платежів/хмарних міграцій/deploy немає.

## Попередній checkpoint

# S05-04: серверна модель тарифного доступу — 2026-11-22

Уточнення власника 2026-11-22: Stripe підключений; тестові платежі дозволені.
Не називати Stripe непідключеним: у новому runtime ще немає Checkout/webhooks.
Дозвіл збережено в `docs/decisions.md`; G_STRIPE_TEST ще не перевірений.
Коміт S05-04 `a912417` успішно запушений у origin/task/execution-v4.

Завершено S05-04: чиста policy обчислює можливості з довіреної підписки,
поточного часу й готовності функцій. Прострочення/відмова закриває платні дії;
читання власного профілю/історії не залежить від оплати. Plus не надає щотижневої
ручної перевірки; усі можливості за замовчуванням закриті до readiness.

Міграція 0011 додає billing_customers/subscriptions, RLS та обмеження.
0009 із картки вже зайнята preferences; стару історію не змінено. Runtime
може читати лише власну підписку й не може видавати/змінювати доступ. Нових
API/UI/платежів немає. Production writer — майбутній перевірений billing boundary.
Хмарний runner залишається на погодженій 0010; 0011 у хмарі не застосовували.

RED: 53 assertions про відсутній billing-модуль. GREEN: 137 перевірок
(56 нових і 81 регресійна), реальна ізольована PostgreSQL/Supabase через Colima.
Перевірені owner/RLS, заборонені grants, expiry, конкурентні дублікати, свіже
читання після revocation, upgrade/repeat/rollback і захист downgrade.
CI registry: окремий RED 1/8, потім GREEN 8/8. Після підключення таблиць до
перевірки ізоляції повторні 31 migration tests green (перетинаються зі 137).
Ruff/mypy/linear head пройшли. Незалежне read-only review approved.

Evidence: `.workflow/evidence/S05-04.json`. База перед роботою: 03880b6.

Наступна картка — S05-05: спільні серверні auth/role/paid guards.
Stripe/webhooks/hosted 0011/реальний AI цією перевіркою не підтверджені.

## Попередній checkpoint

# S05-03: публічний шлях і тарифи - 2026-11-19

Завершено S05-03. Із тарифів можна перейти до доступної реєстрації без
гостьової анкети. Доступність визначає сервер (email або Google), а не чернетка.
Вибір пакета зберігається; ціни й умови trial незмінні. Вибір не активує
підписку, оплату чи права доступу. Landing/noscript пояснюють поточну готовність.

RED: 5 очікуваних failures, 10 passed. GREEN: 32 browser cases public pages,
guest onboarding і onboarding entry. Read-only review approved.
На запущеному локальному сайті з hosted backend перевірено 16 анонімних
сторінок: 390/1440, light/dark, UK/EN; усі200, без overflow/JS errors.
Вісім переходів із вибраного Pro після reload відкрили форму реєстрації.
Особисто переглянуто вісім screenshots; вони лише в ignored private-evidence.
Акаунти не змінювались; реальний OAuth/оплата цією перевіркою не підтверджені.

Evidence: `.workflow/evidence/S05-03.json`. Базовий30e6f6f запушений.
Наступна картка: S05-04, серверна модель тарифного доступу до Stripe.

## Попередній checkpoint

# Відступи та помилки анкети - 2026-11-19

За проханням власника форма має більше простору: між категоріями28px,
підписом і вибором12px, картками24px desktop/16px mobile. Прибрано конфлікт
із cabinet paragraph reset. Обов'язкові імена/цілі/рівень/дні/тривалість
мають локальні червоні пояснення після Далі/Зберегти; виправлення ховає
повідомлення й прибирає його з accessible description. UK/EN працює наживо.
Optional-поля, API, БД й анімації збереження незмінні.

Mobile відкриває секцію з помилкою, фокусує поле та прокручує групу в центр,
щоб підказка не опинилась під sticky save. Візуально перевірено390/1440,
light/dark, UK/EN на синтетичних даних, 0browsererrors/overflow.

RED5 початкових сценаріїв; окремі RED для accessible-description після
корекції та перекриття hint панеллю. GREEN34browsercases; після останнього
scrollfix18affectedcases (перетинаються, не52унікальних). Reviewapproved.
Evidence: `.workflow/evidence/profile-validation-2026-11-19.json`.
Screenshots лише в ігнорованій private-evidence/profile-validation-2026-11-19.
Фізична телефонна клавіатура/hosted save не перевірялися в цій UI-правці.
Базовий cf165d3 запушений. Наступний roadmapкрок: S05-03.

## Попередній checkpoint

# Автономна перевірка онбордингу - 2026-11-19

Завершено погоджений крок 2 без участі власника: створено синтетичні акаунти
через реєстрацію в ізольованій локальній Supabase, підтверджено email через
локальну пошту, перевірено незавершений онбординг, save/reload і повторний
вхід у новому браузерному контексті. Реальні Auth/DB/API, без підміни відповідей
у повному сценарії. Hosted-акаунт власника не змінювався.

Повний сценарій: 68 перевірок, 15 станів/знімків, 0 JS помилок. Реальний offline
submit показує анімацію помилки, зберігає введення; після відновлення мережі
retry зберігає дані без зайвої ревізії. Missing/stale CSRF403, actor/role injection422,
stale questionnaire409. Завершена анкета веде на dashboard після нового входу.

Знайдено й виправлено: ранній вибір теми губився під час GET preferences;
поле теми/мобільний підсумок не слідували за header; повільне завантаження
профілю могло відновити старе значення. RED відтворено окремо: 3+2+1 failures.
GREEN: 73 browser cases до останньої правки профілю; 20 affected cases після
неї (перетинаються з 73); 12 JS tests. Read-only review approved.

Після останньої правки: 12 реальних сторінок/розмірів/тем успішні, без overflow
і JS errors; select відповідає темі. Особисто переглянуто desktop/mobile,
light/dark, початкові кроки, результат успіху й помилки. Приватні screenshots,
логіни та replay scripts у private-evidence/onboarding-roundtrip-2026-11-19;
credentials0600, директорія0700, Git їх не відстежує.

Evidence: `.workflow/evidence/onboarding-roundtrip-2026-11-19.json`.
Базовий коміт 7816e9e запушений; цей follow-up має окремий commit.
Це локальна перевірка: нова hosted email registration/Google OAuth і hosted
save/relogin не перевірялися тут. Схема, провайдери, ціни незмінні.
Наступний крок: S05-03, погоджені публічні сторінки й тарифи.

## Попередній checkpoint

# Відновлення доступу до кабінету — 2026-11-19

Завершено перший погоджений крок: відтворені й виправлені збої повторного
використання закритого DB-з’єднання та необроблена помилка фінального читання
сесії. Обидва runtime-пули мають pre-ping; final session read повертає
контрольований503 при тимчасовому збої без logout/replay/витоку даних.
Схема, права, анкета, UI та провайдери незмінні. Це follow-up S03-06.

RED: 5 нових сценаріїв впали за очікуваною причиною; GREEN: ті самі5 пройшли.
Affected regression: 203 passed + 23 після виправлення PATH для вже встановленого
локального Supabase CLI; загалом226 різних сценаріїв, без skip. Початкові
collection/setup errors записані в evidence. Read-only review approved.

Hosted після перезапуску локального сервера: session200/authenticated/complete,
root→dashboard; overview/progress/profile200 на1440/390; шість read-only
session checks200, account writes0, browser/server errors0. Особисто переглянуто
шість screenshots, приватні поля замасковані; private-evidence не tracked.
Старий503 не має збереженої причини: не називати його точну причину доведеною.

Evidence: `.workflow/evidence/session-db-recovery-2026-11-19.json`.
Базовий коміт dbdb8e9 запушений. Наступний крок — повний сценарій
вхід → онбординг/кабінет → збереження → повторний вхід; потім S05-03.
Справжній hosted save/relogin у цьому read-only кроці не перевірявся.

## Попередній checkpoint

# Порожній прогрес — 2026-11-19

/progress має новий empty-state: одноразова анімація сходинок до зеленої
крапки, пояснення й «До огляду». Reduced motion — статично. Порожні метрики,
heatmap і вкладки з цієї сторінки прибрано; невикористаний JS/CSS видалено.
Dashboard/анкета/анімація збереження/схема/API/серверні guards незмінні.

Локально: 11 browser cases кабінету + 9 профілю green; додаткові 4 geometry
перевірки для коректного знімка кінцевої теми перекривають профільний suite.
Особисто переглянуто progress320/390/1440 в обох темах, overview/profile390/1440,
український progress desktop і кадри анімації 0/1400/3450 мс. Review approved.
Evidence: `.workflow/evidence/progress-empty-2026-11-19.json`.

Hosted повторна перевірка env_blocked: /progress повернув503 до рендеру
сторінки двічі; причина auth/DB guard ще не встановлена. Не називати hosted
перевірку успішною. Наступна дія — діагностика цього503; після неї S05-03.
Приватні скріншоти лишаються поза Git. Базовий коміт 6d0eb12 запушений.

## Попередній checkpoint

# Корекція геометрії кабінету — 2026-11-19

Виправлено за скріншотом власника: знак h. зліва, назва справа, спільний
вертикальний центр і центрування групи в sidebar. Загальне SVG-правило
звужено до header/workout art: воно перебивало приховування desktop-chevron
профілю та роздувало legend до 602 px. Mobile sticky save узгоджено з
16 px відступом кабінету (раніше виходив на 2 px за екран).

15 браузерних перевірок пройшли: кабінет, форма/save feedback, геометрія
390/1440 у двох темах. Read-only review схвалено. У сесії власника
перевірено центр логотипа (зсув 0 px), legend 20 px, desktop-chevron hidden;
account writes = 0. Evidence: `.workflow/evidence/cabinet-alignment-2026-11-19.json`.
Базовий коміт 517542d запушений. Приватні файли й screenshots поза Git.
Наступна картка S05-03; SQL/API/анімації не змінені.

## Попередній checkpoint

# Поточний checkpoint — окремий кабінет, 2026-11-19

Погоджене уточнення S05-02: C1-кабінет має власні «Огляд / Прогрес / Профіль»,
бічне меню на desktop і бургер на телефоні. «Сьогодні» прибрано з navbar;
«Напрями / Методика / Тарифи» залишені гостьовому шляху. Root/plans для
підтвердженої сесії перенаправляють за completion; /progress має той самий
серверний guard, що /dashboard. Публічні сторінки доступні при збої auth,
але protected views лишаються fail-closed.

Огляд: блок поточного заняття, показники, карта регулярності. Прогрес:
п’ять доступних із клавіатури вкладок. Даних тренувань ще немає: тільки
чесні порожні стани; це не реалізація тренувального рушія чи аналітики S08–S10.
Форма й погоджені save-анімації залишилися в кабінеті. Нових міграцій немає.

Локально: isolated DB 9; HTTP/auth 61; JS 61; широкий browser run 51 passed
і одна знайдена помилка stale-cookie. Після виправлення фінальний affected
subset 24 passed (перекриває попередній run); уточнення мобільних вкладок
перевірено окремо: 6 passed. Подробиці, RED/GREEN й review у
`.workflow/evidence/member-cabinet-2026-11-19.json`.

Hosted read-only у сесії власника: root → dashboard, session complete,
progress 200 і вкладки працюють, profile 200 і форма завантажується;
жодного account write. Локальний кабінет залишено відкритим у Chromium.
Приватні CV/кар’єрні/бізнес-матеріали й скріншоти поза Git.
Базовий checkpoint перед цією зміною: 65dad6f, запушений у task/execution-v4.
Наступна roadmap-картка S05-03 — звірка публічного шляху й тарифів.

## Попередній checkpoint

# Поточний checkpoint — завершення онбордингу й мова, 2026-11-19

Виконано погоджене уточнення S05-02: `/dashboard` перевіряє сесію й наявність
завершеної анкети через БД/RLS. Незавершена → `/profile`, завершена → кабінет;
повторний Google/email вхід не повторює завершений онбординг. Помилка перевірки
не відкриває кабінет. Session completion може бути null (невідомий), не false.
Публічна головна/тарифи доступні без покупки. Сьогоднішнє заняття ще не реалізоване:
кабінет показує чесний порожній стан до S08–S09.

UA/EN і тема зберігають DOM форми, вибір і активний крок. Новий default після
email/Google-входу та першого успішного save — dashboard. Схема/ціни незмінні.
Браузерна регресія: 81 passed, 4 старих очікування очищення пароля при reload
переглянуто за новим контрактом; фінальний affected subset 32 passed, пароль
лише в DOM, не storage. HTTP/auth 61, JS 61, DB regression 41 + фінальні entry 7
(частково перекриваються); Ruff/mypy runtime/нового тесту пройшли.
У спільній OAuth-фікстурі є 8 попередніх lint-зауважень (такі самі в HEAD). Read-only review схвалив після
виправлень перекладу тривалості/title/мови OAuth.

Live після входу власника: /api/session = 200, authenticated=true,
setup_required=false; /dashboard = 200. Прямий /onboarding → 303 → dashboard,
анкета не показується. UA/EN без перезавантаження підтверджено. Записів у профіль
чи анкету не було. Перевірено наявний завершений акаунт із хмарною БД; сценарій
нової реєстрації/першого Google-входу окремо не виконувався.
Реалізація f54e0f3 запушена в origin/task/execution-v4.
Мобільний гостьовий UI перевірено; скріншоти лише private-evidence, поза Git.
Докази: `.workflow/evidence/onboarding-entry-2026-11-19.json`.
Наступна roadmap-картка: S05-03. Нових міграцій немає.

## Попередній checkpoint S05-02

# Поточний checkpoint — S05-02 гостьовий онбординг, 2026-11-19

## S05-02 завершено локально; hosted save підтверджено

Додано /onboarding: два кроки (цілі/рівень → графік), перехід до тарифів і
реєстрації. POST /api/onboarding/draft перевіряє allowlist і строгий Origin;
це валідація, не запис у БД. Несекретні відповіді зберігаються в поточній вкладці
до 24 годин; після підтвердження сесії прив’язуються до namespace акаунта.
Порожня анкета підставляється для перегляду; наявна вимагає явного «Підставити»;
запис лише через Save із серверною revision. Logout очищає прив’язану чернетку.
Під час запиту поля заблоковані; помилка повертає керування без втрати вибору.
Схема БД й погоджені ціни не змінені. Оплата/AI ще недоступні.

Перевірки: 64 e2e, 61 JS, 61 HTTP/auth, 16 isolated DB; Ruff/mypy пройшли.
Read-only review: виправлено втрату нового вибору під час pending POST, схвалено.
Реальна сесія власника: PATCH profile = 200, PUT onboarding = 200; успішна
анімація shift → hold → paint → result; після reload відповіді незмінні,
ревізія збільшилась на один. Жодних синтетичних відповідей у цьому hosted smoke.
Гостьовий Google/email roundtrip поки перевірений лише через synthetic auth
boundary у браузерних тестах; фізичний телефон/Safari не перевірені.
Докази: `.workflow/evidence/S05-02.json`. Приватні файли лишаються поза Git.
Наступна картка: S05-03 (звірка публічного шляху й тарифів).

## Попередній checkpoint — S05-01, 2026-11-18

Профіль = форма з анкетою (цілі, рівень, 1–3 дні, час, 30/45/60/90 хв, рік народження/зріст/вага
необов’язково). Обмеження однакові в UI/API/БД; міграція 0010; setup_required → одноразовий
перехід у профіль. Хмара: 0010 застосовано власником 2026-11-18, незалежна read-only перевірка таблиці/RLS пройшла. Докази: `.workflow/evidence/S05-01.json`.

## Хмарна міграція 0010 завершена — 2026-11-18

Власник дозволив застосування та виконав підготовлену команду з прихованим
паролем postgres. Результат: Applied migration upgrade to Alembic 0010;
ownership and RLS verified. Baseline 0006 незмінний; новий approved target 0010.
Незалежна read-only перевірка через runtime-з’єднання: таблиця анкети існує,
власник postgres, RLS увімкнено, три own-row політики, anon/authenticated/
studio_auth_runtime/studio_worker без доступу, без user context записи не видно.
Локально: 42 DB тести пройшли (0009→0010, повторний запуск, збереження даних,
відмова при drift політик/дозволів, API анкети), Ruff і mypy пройшли.
Хмарний gate 0010 закрито. Повний ручний save через браузер у хмару ще не перевірений.
Докази: `.workflow/evidence/cloud-0010-2026-11-18.json`.
Наступний roadmap-крок залишається S05-02.

## Анімації та мобільний UX закомічено й запушено — 2026-11-18

Анімації вже підключені: member/profile.html → profile.js → playSaveFeedback,
після відповіді на submit. Runtime — SVG/JS/CSS у server/static, GIF/відео не потрібні.
Погоджені зміни анімацій, мобільної форми й меню перевірено разом:
56 JS тестів + 56 браузерних сценаріїв пройшли, read-only review без блокерів.
Усі 323 файли private-evidence ігноруються, відстежуваних приватних файлів немає.
Коміт 6e89eb2 запушено в origin/task/execution-v4 явним списком файлів.
Ручне хмарне збереження ще не перевірене; міграцію 0010 застосовано (див. вище).
Докази: `.workflow/evidence/save-feedback-delivery-2026-11-18.json`.

## Погоджені анімації збереження — 2026-11-18

Залишено поточні реалізовані варіанти:
- Успіх: виштовхування на опорному плечі, утримання 1 с,
  контурний водоворот у зелене коло з білою галкою та «Збережено» (v3).
- Помилка: втрата балансу, водоворот ще під час падіння до приземлення,
  червоне коло з білим хрестиком та «Виникла помилка» (v4).

Власник погодив обидва варіанти й доручив прибрати непотрібні.
Погоджені записи: `private-evidence/save-feedback-approved/success.mp4`
і `private-evidence/save-feedback-approved/error.mp4` (синтетичні API, поза Git).
Видалено застарілі/дубльовані медіафайли, старі capture-скрипти,
окрему сторінку tools/previews/save-feedback та її невикористовуваний previewPose.
Мобільні UI-знімки й історію RED/GREEN збережено; шляхи в evidence актуалізовано.
Докази руху: `.workflow/evidence/save-motion-2026-11-18-v3.json`,
`.workflow/evidence/save-motion-2026-11-18-v4.json`.
Анімації лише після відповіді на відправку форми. Хмарний gate 0010 закрито (див. вище).
Очищення не змінює погоджені рухи; 5/5 браузерних перевірок форми пройшли.
Докази: `.workflow/evidence/save-feedback-cleanup-2026-11-18.json`. Commit/push не виконували.

## UX-виправлення за дорученням власника — 2026-11-18

Локально перероблено падіння (контакт ноги → згинання коліна → відрив кисті → бік),
анімація лише після відповіді сервера, секундний hold успіху, пропуск/reduced-motion,
повернення фокусу. На телефоні бургер-меню, покрокове перше заповнення та акордеон
редагування; великі radio-варіанти, нижні кнопки, числові поля по одному в ряд.
Виправлено конфлікт inert при відкритті меню під час запиту.
Перевірено 56 браузерних сценаріїв (55/56 у загальному запуску, після виправлення
гонки тесту logout — 8/8 його suite), 50 JS тестів. Знімки 320/390/1440, обидві теми,
UI-знімки — в ігнорованій `private-evidence/save-mobile-2026-11-18/`.
Старі записи анімацій із цієї папки видалено після погодження фінальних варіантів. Не перевірено фізичний телефон/Safari
та hosted збереження з 0010. Докази: `.workflow/evidence/save-mobile-2026-11-18.json`.
Наявні на початку незакомічені зміни меню збережено й допрацьовано; коміту/push
цього доручення не робили. Наступний roadmap-крок залишається S05-02.

## Попередньо — макет кабінету (профіль + прогрес), 2026-11-16

Власник визначив зміст профілю й метрики прогресу (`docs/decisions.md`,
«Профіль і прогрес»), включно з heat map регулярності як у GitHub. Зроблено
синтетичний макет у стилі C1: `tools/previews/cabinet/{profile,progress}.html`
(390/1440, обидві теми, без помилок/переповнення). Чекає погодження власника;
логіку не реалізовано. Сервер 8000 перезапущено на поточному коді (власник
дозволив); /api/me у хмарі = 503 (немає DATABASE_URL і міграцій 0008/0009).

## Хмарна міграція 0007–0009 (дозвіл власника 2026-11-17)

`tools/migrate_cloud.py`: APPROVED_CLOUD_REVISION=0009 (adoption лишається 0006);
тести: прийнята база 0006 → 0009 з незмінними даними; DB suites зелені.
Web-логін тепер відхиляється, якщо ширший за studio_web (UnsafeWebRole).
SQL для логіна: `supabase/web-login.sql`; інструкція: `.workflow/REGISTRATION_BASELINE.md`.
Статус: застосовано власником; хмара на 0009, studio_web_app працює, /api/me = 401 без входу (раніше 503).

## Наступний крок

Після погодження макета: розкласти профіль/прогрес на картки roadmap
(вік/зріст/вага — G_PRIVACY; метрики залежать від S08/S09 тренувальних фактів).

## Попередньо — S04-06 profile & preferences

S04-06 виконано локально: сторінка /profile (ім’я, прізвище, мова, тема),
API /api/me/profile і /api/me/preferences (ревізія, 409 при конфлікті) від імені
studio_web під RLS; міграція 0009 (studio.user_preferences). Тема акаунта
зберігається під studio:account:<id>:theme і очищається при виході.
Review знайшов 2 гонки теми на клієнті — виправлено й перевірено в браузері.
У хмарі: DATABASE_URL не налаштовано, 0008/0009 не застосовано → /api/me = 503.
Докази: `.workflow/evidence/S04-06.json`.

## Попередньо — S04-05 coach bootstrap

S04-05 виконано локально: роль coach видає лише власник CLI
`python -m studio.accounts.cli grant-coach|revoke-coach <auth_user_id> --actor <ім'я>`
(операторський DB-доступ, не email), з аудитом у новій таблиці
`studio_private.audit_events` (міграція 0008, RLS, без грантів runtime-ролям).
RED 4→GREEN 4; check_migrations усі набори зелені; review clear.
У хмарній БД 0008 НЕ застосовано — потрібен дозвіл власника.
Докази: `.workflow/evidence/S04-05.json`.

## Попередньо — S04-04 identity linking

S04-04 виконано локально: профіль = auth UUID, без злиття за email. 4 тести
(`server/tests/security/accounts/test_identity_linking.py`), 2 ключові мутації
зловлено, regression 127. Код не змінювався. Докази: `.workflow/evidence/S04-04.json`.
Власник 2026-11-16: лише необхідні й критичні тести, без надмірності.

## Попередньо — Apple видалено, S04-03 skipped

За рішенням власника Apple-вхід видалено з коду (allowlist лише google, налаштування
oauth_apple_enabled прибрано, docs оновлено); S04-03 — skipped, S04-04 тепер залежить
від S04-02. CHECK у БД (0004) ще допускає 'apple' — застосунок не записує.
RED→GREEN; checks.py exit 0; DB suites 202. Докази: `.workflow/evidence/S04-03.json`.
Причина й правила для агентів: `docs/adr/apple-sign-in-removed.md` (посилання також в AGENTS.md).

## Попередньо — S04-02 oauth callback

S04-02 виконано локально (IMPLEMENTED_LOCAL). Поведінка callback уже була з S04-01a;
додано HTTP-тести `server/tests/security/accounts/test_oauth_callback.py`
(DB-suite замість contracts/, бо contracts у CI без БД): replay, чужий браузер,
скасування з повторною спробою, профіль один раз, redirect лише на дозволений шлях,
code не в серверних логах. 7 GREEN; DB suites 201; 6 мутацій зловлено; review —
перевірку логів посилено. Докази: `.workflow/evidence/S04-02.json`.

## Попередньо — S04-01 oauth attempt

S04-01 виконано локально (IMPLEMENTED_LOCAL). Поведінку вже реалізувала S04-01a,
тому RED поведінки немає (чесно записано); додано тести картки
`server/tests/security/accounts/test_oauth_attempt.py`: PKCE verifier на кожну
спробу, allowlist return_to і провайдерів, паралельні старти без змішування.
GREEN 15; regression security+oauth+contracts 209; 6 мутацій зловлено; review —
2 слабкі асерти виправлено. Докази: `.workflow/evidence/S04-01.json`.

## CI-ремонт (2026-11-16)

CI був червоний з 4b4c4b4: (1) pip-audit — CVE-2026-126360 у opentelemetry-api
1.45.1 → оновлено до 1.45.2 у uv.lock; (2) з 7544ace DB-job — тест відновлення
шукав лист за українською темою; тепер тема береться з supabase/config.toml.
Також `server/tests/security/accounts` (S04-01) додано в DB_SUITES CI.
Локально: baseline checks.py зелений; DB suites 179 passed; tools/tests 68.

## Попередньо — S03-11 auth local e2e

S03-11 виконано локально (IMPLEMENTED_LOCAL, live_verified=false).
Наскрізний gate на реальному local Supabase test stack без моків:
register → код лише з loopback Mailpit (лист видаляється в catcher) →
verify → session → logout (CSRF) → login. Профіль пов'язаний з реальним
managed `auth.users` (validated FK), повторний login не створює профіль,
після logout стара cookie дає 401, а upstream refresh token відхиляється.

Нове: `tools/local_auth_fixture.py`, `server/tests/integration/auth/test_auth_local_e2e.py`.
RED: ImportError відсутньої фікстури. GREEN: 4 passed; regression
`server/tests/integration/auth`: 100 passed; мутаційна перевірка ловить
невидалений лист і відсутній auth user. Review — clear.
Докази: `.workflow/evidence/S03-11.json`.

Запуск: Colima `studio-s01`, `DOCKER_HOST=unix://$HOME/.colima/studio-s01/docker.sock
DOCKER_CONTEXT=default .venv/bin/python -m tools.local_stack test .venv/bin/python -m pytest …`.

Не підтверджено: hosted email/SMTP, Google OAuth live, браузерний шлях цього gate.
Hosted OTP/recovery, key rotation, cloud 0007 та provider gates лишаються відкритими.
Попередній checkpoint (мобільна навігація, `9ff4f3d`): `history/2026-11-08-mobile-navigation.md`.

## Live-перевірка hosted dev (2026-11-16)

Google-вхід працює (з боку власника). Лист на новий аліас доставлено вбудованим
SMTP Supabase, але hosted-шаблон надсилає посилання, а не 6-значний код —
підтвердження на hosted неможливе, доки шаблон не змінено (на поточному плані
редагування недоступне). Для наявного email лист не надсилається навмисно;
на сторінці коду додано нейтральну підказку.
Потім: домен handbalancers.com (Cloudflare), Resend SMTP `no-reply@mail.handbalancers.com`,
англійські шаблони в дизайні застосунку, OTP 6 цифр. Власник підтвердив: лист
реєстрації й скидання пароля у «Вхідних», обидва сценарії пройдені. DMARC p=none опубліковано. Докази:
`.workflow/evidence/live-auth-check-2026-11-16.json`. G_SMTP/G_AUTH_PROVIDERS — pending.

## Наступний крок

S05-01 `onboarding_model` — Сохранить анкету без медицинского scoring (`tools/roadmap.py next`).
