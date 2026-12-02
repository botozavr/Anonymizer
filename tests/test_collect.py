import zipfile
from pathlib import Path

import openpyxl
import pymupdf
from lxml import etree

from anonymizer.collect import collect_terms
from anonymizer.core import Anonymizer


def test_collects_from_xlsx_gge_and_pdf(tmp_path: Path):
    # XLSX с подписями
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Поставщик"
    ws["B1"] = "ООО «Пример-Строй»"
    ws["A2"] = "ИНН"
    ws["B2"] = "0000000018"
    wb.save(tmp_path / "terms.xlsx")

    # GGE с кодом ТЦ_
    (tmp_path / "estimate.gge").write_text(
        '<Construction><Code>ТЦ_20.2.12.03_77_0000000018_21.02.2025_02_2.1</Code></Construction>',
        encoding="utf-8",
    )

    # PDF с почтой и телефоном
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_font(fontname="F0", fontfile="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    page.insert_text(
        (50, 80),
        "ООО «Тест-Сервис», user@example.org, +7 (4922) 53-77-08",
        fontname="F0",
        fontsize=10,
    )
    doc.save(tmp_path / "kp.pdf")
    doc.close()

    a = Anonymizer(seed="test")
    collect_terms(tmp_path, a)

    assert a.get("ООО «Пример-Строй»")
    assert a.get("0000000018")
    assert a.get("user@example.org")
    assert a.get("+7 (4922) 53-77-08")
    assert a.get("ООО «Тест-Сервис»")


def test_filename_suffix_is_not_part_of_organization(tmp_path: Path):
    wb = openpyxl.Workbook()
    wb.active["A1"] = "ООО «Пример-Строй»"
    wb.save(tmp_path / "01 ООО Пример-Строй.xlsx")

    a = Anonymizer(seed="test")
    collect_terms(tmp_path, a)

    assert a.get("ООО Пример-Строй.xlsx") is None
    assert a.get("ООО Пример-Строй")
