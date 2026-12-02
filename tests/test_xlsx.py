from pathlib import Path

import openpyxl
from openpyxl.styles import PatternFill

from anonymizer.core import Anonymizer
from anonymizer.handlers.xlsx import anonymize_xlsx


def _make_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ВОР1+"
    ws["A1"] = "ООО «Пример-Строй»"
    ws["A2"] = "ИНН 0000000018"
    ws["A3"] = "=1+2"
    ws["A4"] = "https://example.org"
    ws["B1"] = 123.45
    ws["B2"] = "=A2"
    ws.column_dimensions["A"].width = 42
    ws["A1"].fill = PatternFill("solid", fgColor="FFFF00")
    wb.properties.creator = "Иванов И.И."
    wb.save(path)


def test_xlsx_replaces_text_keeps_formulas_and_styles(tmp_path: Path):
    src = tmp_path / "in.xlsx"
    dst = tmp_path / "out.xlsx"
    _make_workbook(src)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")
    a.add("person", "Иванов И.И.")

    result = anonymize_xlsx(src, dst, a)

    assert result.status == "ok"
    assert result.replacements >= 4
    wb = openpyxl.load_workbook(dst)
    ws = wb.active
    assert ws["A1"].value == "Организация 001"
    assert "0000000018" not in str(ws["A2"].value)
    assert ws["A3"].value == "=1+2"
    assert ws["B2"].value == "=A2"
    assert ws["B1"].value == 123.45
    assert ws.column_dimensions["A"].width == 42
    assert ws["A1"].fill.fgColor.rgb == "00FFFF00"
    assert "Иванов" not in (wb.properties.creator or "")
    assert ws.title == "ВОР1+"
