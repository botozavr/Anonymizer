# Сторонние компоненты

Проект использует следующие сторонние библиотеки и ресурсы. Условия их
лицензий действуют отдельно от кода проекта.

| Компонент | Назначение | Лицензия |
|---|---|---|
| PyMuPDF | чтение, redaction и сборка PDF | AGPL-3.0 или коммерческая лицензия Artifex |
| openpyxl | XLSX | MIT |
| xlrd | чтение XLS | BSD-3-Clause |
| xlwt | запись XLS | BSD-3-Clause |
| xlutils | копирование XLS с сохранением стилей | MIT |
| python-docx | DOCX | MIT |
| lxml | XML | BSD-3-Clause |
| doc2txt | извлечение текста из DOC | MIT; внутри antiword (GPL-2.0) |
| olefile | чтение OLE-контейнеров WPS/DOC | BSD-2-Clause |
| DejaVu Sans | шрифт для кириллицы в PDF | Bitstream Vera / DejaVu License |

Текст лицензии DejaVu Sans находится в
`anonymizer/assets/DejaVuSans.LICENSE.txt`.

Перед распространением портативной сборки, содержащей PyMuPDF и antiword,
проверьте условия AGPL/GPL и при необходимости получите коммерческую
лицензию или замените компонент.
