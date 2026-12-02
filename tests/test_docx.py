from pathlib import Path

import docx

from anonymizer.core import Anonymizer
from anonymizer.handlers.docx import anonymize_docx


def _make_docx(path: Path) -> None:
    d = docx.Document()
    d.add_paragraph("Поставщик: ООО «Пример-Строй»")
    table = d.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "ИНН"
    table.cell(0, 1).text = "0000000018"
    section = d.sections[0]
    section.header.paragraphs[0].text = "ООО «Пример-Строй»"
    d.core_properties.author = "Иванов И.И."
    d.save(path)


def test_docx_replaces_body_table_header_and_properties(tmp_path: Path):
    src = tmp_path / "in.docx"
    dst = tmp_path / "out.docx"
    _make_docx(src)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")
    a.add("person", "Иванов И.И.")

    result = anonymize_docx(src, dst, a)

    assert result.status == "ok"
    d = docx.Document(dst)
    assert "Пример-Строй" not in d.paragraphs[0].text
    assert "0000000018" not in d.tables[0].cell(0, 1).text
    assert "Пример-Строй" not in d.sections[0].header.paragraphs[0].text
    assert "Иванов" not in (d.core_properties.author or "")
