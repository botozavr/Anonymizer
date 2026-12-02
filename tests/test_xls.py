from pathlib import Path

import xlrd
import xlwt

from anonymizer.core import Anonymizer
from anonymizer.handlers.xls import anonymize_xls


def _make_xls(path: Path) -> None:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("ССР")
    ws.write(0, 0, "ООО «Пример-Строй»")
    ws.write(1, 0, "ИНН 0000000018")
    ws.write(2, 0, 123.45)
    wb.save(str(path))


def _make_styled_xls(path: Path) -> None:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("ООО «Пример-Строй»")
    style = xlwt.easyxf(
        "font: bold on, colour red; "
        "pattern: pattern solid, fore_colour yellow; "
        "borders: left thin, right thin, top thin, bottom thin; "
        "align: wrap on, vert centre"
    )
    ws.write(0, 0, "ООО «Пример-Строй»", style)
    ws.write(1, 0, "ИНН 0000000018", style)
    ws.write_merge(2, 3, 0, 1, "Объединено", style)
    ws.col(0).width = 5000
    wb.save(str(path))


def test_xls_replaces_strings_and_keeps_numbers(tmp_path: Path):
    src = tmp_path / "in.xls"
    dst = tmp_path / "out.xls"
    _make_xls(src)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")

    result = anonymize_xls(src, dst, a)

    assert result.status == "ok"
    wb = xlrd.open_workbook(str(dst), formatting_info=True)
    ws = wb.sheet_by_index(0)
    assert ws.cell_value(0, 0) == "Организация 001"
    assert "0000000018" not in str(ws.cell_value(1, 0))
    assert ws.cell_value(2, 0) == 123.45
    assert "xls_formatting_lost" not in result.warnings


def test_xls_preserves_styles_widths_and_merged_cells(tmp_path: Path):
    src = tmp_path / "styled.xls"
    dst = tmp_path / "styled_out.xls"
    _make_styled_xls(src)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")

    result = anonymize_xls(src, dst, a)

    assert result.status == "ok"
    assert "xls_formatting_lost" not in result.warnings
    wb = xlrd.open_workbook(str(dst), formatting_info=True)
    ws = wb.sheet_by_index(0)
    assert ws.cell_value(0, 0) == "Организация 001"
    xf = wb.xf_list[ws.cell_xf_index(0, 0)]
    font = wb.font_list[xf.font_index]
    assert font.bold == 1
    assert font.colour_index == 10
    assert xf.background.fill_pattern == 1
    assert xf.background.pattern_colour_index == 13
    assert xf.border.left_line_style == 1
    assert xf.alignment.text_wrapped == 1
    assert ws.colinfo_map[0].width == 5000
    assert ws.merged_cells == [(2, 4, 0, 2)]
