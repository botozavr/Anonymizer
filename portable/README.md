# Портативная сборка для Windows

Сборка проверена с Python 3.11.9 x64. Готовый архив:
`dist/anonymizer-portable-win64.zip`.

## Что нужно заранее

- `python-3.11.9-embed-amd64.zip` с python.org;
- Windows-колёса (`win_amd64`, `cp311`) для зависимостей;
- sdist `xlutils` (у него нет Windows-колеса).

## Скачивание зависимостей

```bash
mkdir -p portable/cache/wheels portable/cache/sdist

python -m pip download \
  --dest portable/cache/wheels \
  --only-binary=:all: \
  --platform win_amd64 --python-version 311 \
  --implementation cp --abi cp311 \
  openpyxl et-xmlfile xlrd xlwt python-docx typing-extensions lxml olefile 'pymupdf==1.24.14'

python -m pip download \
  --dest portable/cache/sdist \
  --no-deps --no-binary=:all: \
  xlutils

curl -L -o portable/cache/python-3.11.9-embed-amd64.zip \
  https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip
```

## Сборка

```bash
python portable/build_portable.py \
  --wheel-dir portable/cache/wheels \
  --wheel-dir portable/cache/sdist \
  --python-zip portable/cache/python-3.11.9-embed-amd64.zip
```

Скрипт также ищет файлы в `portable/cache/`, `.tmp/pyembed`, `.tmp/winwheels*`.

## Состав архива

```
anonymizer-portable/
  run.bat
  README_RU.txt
  LICENSE
  LICENSE_RU.md
  SOURCE_CODE.md
  PRIVACY.md
  TRADEMARKS.md
  THIRD_PARTY_NOTICES.md
  CLIENT_TRANSFER.md
  LICENSES/
  in/          # исходные файлы
  out/         # обезличенные файлы
  private/     # mapping и report, не отправлять
  app/         # код
  libs/        # зависимости
  python/      # embeddable Python
```

`run.bat` обрабатывает всё из `in` и складывает результат в `out`.
`anonymization_mapping.csv` и `report.json` пишутся в `private`, чтобы
получатель не отправил их вместе с очищенными документами.

Для `.doc` структура сохраняется, если на компьютере есть Microsoft Word,
WPS Office или LibreOffice. Без них программа извлечёт только текст и
предупредит об этом в `report.json`.

Если после прогона что-то не заменилось, получатель добавляет значения в
`private/custom_terms.txt` и запускает `run.bat` снова. Формат — по строке на
значение, например `фио: Иванов Иван Иванович` или `организация: ООО «Пример-Строй»`.

## Проверка перед отправкой

- запустить `run.bat` на Windows x64 с 2–3 тестовыми файлами;
- проверить кириллические имена файлов и пути с пробелами;
- убедиться, что в `out` нет файлов с реальными значениями;
- проверить, что `private` не попала в отправляемый архив.

Сборка на Linux не заменяет запуск `python.exe` на Windows.
