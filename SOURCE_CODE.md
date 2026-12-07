# Исходный код

Проект распространяется по AGPL-3.0-or-later. Основной репозиторий:

https://github.com/botozavr/Anonymizer

## Портативная сборка

В архив `anonymizer-portable-win64.zip` входит папка `app/anonymizer/` с
исходным кодом на Python. Этого достаточно, чтобы изучить и собрать версию
программы, относящуюся к нашему коду.

В том же архиве лежит папка `src/`: в ней `anonymizer/`, `tests/`,
`pyproject.toml` и `portable/build_portable.py` — исходники, из которых
собирается продукт. Точный тег и коммит указаны в `VERSION.txt` и ниже.

## Релиз

- Тег: `v1.0-20261207`
- Коммит: см. `VERSION.txt` в архиве или `git rev-parse v1.0-20261207`
- Исходники на теге: https://github.com/botozavr/Anonymizer/tree/v1.0-20261207

Тег ставится на конкретный коммит, поэтому ссылка не «плывёт» вместе с `main`.

## Сторонние компоненты

- PyMuPDF 1.24.14 — https://github.com/pymupdf/PyMuPDF
- MuPDF (входит в PyMuPDF) — https://github.com/ArtifexSoftware/mupdf
- Python 3.11.9 — https://www.python.org/downloads/source/
- Остальные библиотеки — ссылки в `THIRD_PARTY_NOTICES.md`.

Исходники PyMuPDF/MuPDF распространяются их авторами по AGPL-3.0. Если нужен
исходный код именно использованной версии, напишите через Issues репозитория:
https://github.com/botozavr/Anonymizer/issues

Мы предоставим соответствующий исходный код в порядке, предусмотренном AGPL,
в том числе на физическом носителе за стоимость носителя и доставки.
