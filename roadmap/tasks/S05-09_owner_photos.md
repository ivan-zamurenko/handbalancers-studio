# S05-09 — Лише оригінальні фото Івана у студії

Замінити демонстраційне зображення стійки на знімки тренера з його публічного допису. Використовувати лише знімки власника. Без сторонніх завантажень і зміни техніки.

## Перевірки

- Фото в static збігаються із кадрами 2 і 1 допису Івана. Згенерованих фотографій серед ресурсів застосунку немає.
- Головна й каталог мають локальні фото з джерелом та описом двома мовами. Стійка вміщується повністю.

- Для вільної стійки у прототипі Focus показано оригінальний розбір Івана з опорою на блоки. Згенерований постер прибрано.

## Межі змін

server/static/images/studio-balance.jpg, server/static/images/ivan-coach.jpg, server/templates/public/index.html, server/templates/member/programs.html, server/static/css/school.css, server/static/css/programs.css, server/tests/contracts/test_owner_photos.py, docs/decisions.md, tools/previews/training-flow/app.js, tools/previews/training-flow/assets/cinema-handstand.png, tools/previews/training-flow/assets/ivan-line.jpg, tools/previews/training-flow/README.md, tools/previews/training-flow/cinema-browser-check.mjs, tools/previews/training-flow/flow.css. Без змін БД.

```sh
python -m pytest server/tests/contracts/test_owner_photos.py -q
```

Коміт `feat(public): [S05-09] use only Ivan’s original photos`.
