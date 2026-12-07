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


def test_docx_preserves_run_formatting(tmp_path: Path):
    src = tmp_path / "runs.docx"
    dst = tmp_path / "runs_out.docx"
    d = docx.Document()
    p = d.add_paragraph()
    bold = p.add_run("ООО «Пример-Строй»")
    bold.bold = True
    p.add_run("  ")
    italic = p.add_run("ИНН 0000000018")
    italic.italic = True
    d.save(src)

    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")
    result = anonymize_docx(src, dst, a)

    assert result.status == "ok"
    out = docx.Document(dst)
    runs = out.paragraphs[0].runs
    assert runs[0].bold is True
    assert runs[-1].italic is True
    assert "Пример-Строй" not in runs[0].text
    assert "0000000018" not in runs[-1].text
