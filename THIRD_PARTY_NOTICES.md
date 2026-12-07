# Сторонние компоненты и лицензии

Anonymizer распространяется по AGPL-3.0-or-later (см. `LICENSE`). Ниже —
сторонние компоненты, которые входят в портативную сборку. Их условия
действуют отдельно от лицензии проекта.

## Основные компоненты

| Компонент | Версия | Назначение | Лицензия | Правообладатель |
|---|---:|---|---|---|
| PyMuPDF / MuPDF | 1.24.14 | чтение, redaction и сборка PDF | AGPL-3.0 (или коммерческая Artifex) | Artifex Software, Inc. |
| Python | 3.11.9 | встроенный интерпретатор | PSF-2.0 | Python Software Foundation |
| openpyxl | 3.1.5 | XLSX | MIT | openpyxl contributors |
| et_xmlfile | 2.0.0 | XML для openpyxl | MIT | openpyxl contributors |
| xlrd | 2.0.2 | чтение XLS | BSD-3-Clause | Stephen John Machin, Lingfo Pty Ltd |
| xlwt | 1.3.0 | запись XLS | BSD-3-Clause | John Machin, Lingfo Pty Ltd |
| xlutils | 2.0.0 | копирование XLS | MIT | Simplistix Ltd |
| python-docx | 1.2.0 | DOCX | MIT | Steve Canny |
| lxml | 6.2.1 | XML | BSD-3-Clause | lxml dev team |
| olefile | 0.47 | OLE-контейнеры `.doc` | BSD-2-Clause | Philippe Lagadec |
| typing_extensions | 4.16.0 | типы для python-docx | PSF-2.0 | Python contributors |
| DejaVu Sans | — | шрифт для PDF | Bitstream Vera / Arev | DejaVu project |

## Где лежат тексты лицензий

- AGPL-3.0 — `LICENSE` и `LICENSES/AGPL-3.0.txt`.
- Python, typing_extensions — `LICENSES/Python-3.11.txt`,
  `LICENSES/typing_extensions.txt`.
- MIT-компоненты — `LICENSES/openpyxl.txt`, `LICENSES/et_xmlfile.txt`,
  `LICENSES/xlutils.txt`, `LICENSES/python-docx.txt`, а также общий текст
  `LICENSES/MIT.txt`.
- BSD-компоненты — `LICENSES/xlrd.txt`, `LICENSES/xlwt.txt`,
  `LICENSES/lxml.txt`, `LICENSES/olefile.txt`, общие тексты
  `LICENSES/BSD-3-Clause.txt` и `LICENSES/BSD-2-Clause.txt`.
- DejaVu — `LICENSES/DejaVuSans.txt` и
  `anonymizer/assets/DejaVuSans.LICENSE.txt`.

## PyMuPDF

PyMuPDF распространяется по GNU Affero GPL v3.0. Это означает, что при
распространении программы на её условиях получатель должен получить
соответствующий исходный код, а программа в целом распространяется по AGPL.
Исходный код проекта открыт, а код на Python входит в портативную сборку в
папке `app/`. Ссылки на исходники PyMuPDF/MuPDF — в `SOURCE_CODE.md`.

MuPDF включает сторонние компоненты (FreeType, LittleCMS, zlib, JPEG и др.).
Их уведомления и лицензии находятся в исходном дистрибутиве MuPDF
(`thirdparty/`); мы их не изменяли. Если нужен полный набор уведомлений,
возьмите его из соответствующего тега MuPDF.

Если нужна закрытая проприетарная поставка, требуется коммерческая лицензия
Artifex Software. Проект такую лицензию не предоставляет и не обещает закрытые
права на PyMuPDF.

## Что было исключено

Ранее в сборке использовался `doc2txt` с бинарником `antiword` (GPL-2.0).
Сейчас `.doc` конвертируется в `.docx` через установленные у пользователя
Word/WPS (COM) или LibreOffice, а при их отсутствии текст читается напрямую
из OLE-потока `WordDocument` через `olefile`. Word, WPS и LibreOffice в
поставку не входят и лицензируются их правообладателями отдельно; `antiword`
и `doc2txt` в поставку не входят.

## Товарные знаки

См. `TRADEMARKS.md`.
