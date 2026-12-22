"""Public starting points, independent of subscription and self-reported experience."""

from dataclasses import dataclass

Pair = tuple[str, str]


@dataclass(frozen=True)
class Level:
    label: Pair
    goal: Pair
    title: Pair
    minimum: Pair
    sessions: tuple[tuple[Pair, Pair], ...]
    outcome: Pair


LEVELS = (
    Level(
        ("Після роботи", "After work"),
        ("Хочу розім’ятися", "I want to loosen up"),
        ("Рух і розтяжка", "Move and stretch"),
        (
            "Досвід не потрібен. Достатньо місця біля стільця та килимка.",
            "No training experience needed. Find space for a chair and a mat.",
        ),
        (
            (
                ("Плечі після ноутбука", "Shoulders after screen time"),
                (
                    "Починаємо сидячи. Розімнемо кисті, порухаємо лопатками й потягнемося руками вгору.",
                    "Start seated with wrist circles, shoulder blade movements and an overhead reach.",
                ),
            ),
            (
                ("Спина й таз після довгого сидіння", "Back and hips after sitting"),
                (
                    "У занятті чергуються повороти корпусу на стільці й перенесення ваги з ноги на ногу стоячи.",
                    "Alternate seated turns with standing weight shifts from one foot to the other.",
                ),
            ),
            (
                ("Вечірня розтяжка", "Evening stretch"),
                (
                    "На килимку приділимо час стегнам і задній поверхні ніг. Завершимо спокійним диханням.",
                    "Move to the mat for hips and hamstrings. Finish with quiet breathing.",
                ),
            ),
        ),
        (
            "Можна залишитися на цьому рівні. Стійки тут немає.",
            "This can be your whole practice. No handstands required.",
        ),
    ),
    Level(
        ("Перша стійка", "First handstand"),
        ("Починаю з нуля", "I’m starting from scratch"),
        ("Перша стійка біля стіни", "Your first wall handstand"),
        (
            "Стійка з нуля. Для перших занять знадобляться вільна стіна, килимок, ремінь і стійкий стілець.",
            "No handstand experience needed. Have a clear wall, a mat, a strap and a sturdy chair ready.",
        ),
        (
            (
                ("Лінія тіла й перша опора", "Body line and first support"),
                (
                    "Спершу стоячи піднімемо руки, не випинаючи ребер. Далі пройдемося долонями до стоп. Наприкінці покажу перший вихід до стіни.",
                    "First, reach overhead without lifting your ribs. Then walk your hands towards your feet. I’ll show you your first wall entry.",
                ),
            ),
            (
                ("Стійка зі стопами на стільці", "Handstand with feet on a chair"),
                (
                    "Почнемо з перенесення ваги на долоні. Зі стопами на стільці навчимося виводити плечі над зап’ястками.",
                    "Start with weight shifts onto your hands. With your feet supported on a chair, practise stacking shoulders over wrists.",
                ),
            ),
            (
                ("Як відштовхнутися від стіни", "How to push away from the wall"),
                (
                    "Покажу, як змінюється положення таза в групуванні. Подивіться, що роблять плечі, коли стопи на мить відриваються від стіни.",
                    "Watch how my hips move in a tuck. Notice what happens to my shoulders as my feet briefly leave the wall.",
                ),
            ),
        ),
        (
            "Основа програми — 8 занять Івана з курсу Handstand 101 Essentials.",
            "Based on Ivan’s eight-session Handstand 101 Essentials course.",
        ),
    ),
    Level(
        ("Без стіни", "Off the wall"),
        ("Біля стіни вже стою", "I can hold at the wall"),
        ("Перші секунди без стіни", "First seconds without the wall"),
        (
            "Ви самостійно виходите в стійку біля стіни, утримуєте її та вмієте повернутися на ноги.",
            "You can enter a wall handstand, hold it and return to your feet under control.",
        ),
        (
            (
                ("Коли стопи відриваються від стіни", "When your feet leave the wall"),
                (
                    "Порівняємо два моменти на відео збоку — з опорою і без неї. Що зміщується першим, плечі чи таз?",
                    "Compare the instant before and after the feet leave the wall. What moves first, your shoulders or your hips?",
                ),
            ),
            (
                ("Як повернути баланс", "Finding balance again"),
                (
                    "Розберемо на прикладі Івана, коли достатньо змінити тиск пальців, а коли вже змінилася лінія всього тіла.",
                    "Use Ivan’s demonstration to distinguish a fingertip adjustment from a change in whole-body alignment.",
                ),
            ),
            (
                ("Вихід у стійку на підлозі", "Freestanding entry"),
                (
                    "Порівняйте кілька спроб. Запишіть, скільки разів вдалося зупинитися в балансі й скільки тривало утримання. У Pro та Pro+ я розберу ваше відео.",
                    "Compare several attempts. Log how many reach balance and how long each hold lasts. On Pro and Pro+ I’ll review your video.",
                ),
            ),
        ),
        (
            "Орієнтир — повторити вдалий вихід у наступному підході.",
            "The next milestone is repeating a successful entry on your next attempt.",
        ),
    ),
    Level(
        ("Advanced / Pro", "Advanced / Pro"),
        ("Хочу освоїти елемент", "I’m working on a skill"),
        ("Ваш елемент з Іваном", "Your skill with Ivan"),
        (
            "Ви впевнено стоїте без стіни й можете повторити вихід. Далі працюємо індивідуально.",
            "You can hold without the wall and repeat your entry. From here the work is individual.",
        ),
        (
            (
                ("Зміна форми в стійці", "Changing shapes"),
                (
                    "Виберемо дві форми й подивимося, у якій частині переходу ви втрачаєте лінію. Саме з неї почнемо.",
                    "Pick two shapes and find the part of the transition where you lose alignment. That becomes your starting point.",
                ),
            ),
            (
                ("Силовий вихід у стійку", "Press to handstand"),
                (
                    "Розкладемо ваш вихід на фази. На першому розборі визначимо, де зникає контроль — під час відриву стоп чи підйому таза.",
                    "Break your press into phases. The first review looks at control during lift-off and hip elevation.",
                ),
            ),
            (
                ("Стійка на одній руці", "One-arm handstand"),
                (
                    "Спочатку Іван оцінить, як ви переносите вагу в стійці на двох руках. За цим відео він підбере підготовчі вправи.",
                    "Ivan first reviews your weight shifts on two hands, then selects the preparatory work from your footage.",
                ),
            ),
        ),
        (
            "Для особистого плану з Іваном оберіть Pro або Pro+. Каталог доступний у кожному тарифі.",
            "Choose Pro or Pro+ for a personal plan with Ivan. Every plan includes the catalogue.",
        ),
    ),
)
