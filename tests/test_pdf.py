from pathlib import Path

import pymupdf

from anonymizer.core import Anonymizer
from anonymizer.handlers.pdf import DEJAVU, anonymize_pdf


def _make_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=DEJAVU)
    page.insert_text((50, 80), "Поставщик: ООО «Пример-Строй»", fontname="F0", fontsize=12)
    page.insert_text((50, 110), "ИНН 0000000018", fontname="F0", fontsize=12)
    page.insert_text((50, 140), "Почта: user@example.org", fontname="F0", fontsize=12)
    doc.save(path)
    doc.close()


def test_pdf_replaces_text_and_keeps_page_readable(tmp_path: Path):
    src = tmp_path / "in.pdf"
    dst = tmp_path / "out.pdf"
    _make_pdf(src)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")

    result = anonymize_pdf(src, dst, a)

    assert result.status == "ok"
    assert result.replacements >= 3
    doc = pymupdf.open(dst)
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "Пример-Строй" not in text
    assert "0000000018" not in text
    assert "user@example.org" not in text
    assert "Организация 001" in text or "Орг. 001" in text
    assert "@example.invalid" in text
    assert len(text.strip()) > 20


def test_pdf_replaces_org_split_across_spans(tmp_path: Path):
    src = tmp_path / "split.pdf"
    dst = tmp_path / "split_out.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=DEJAVU)
    page.insert_text((50, 80), "ООО «", fontname="F0", fontsize=12)
    page.insert_text((88, 80), "ДСМ", fontname="F0", fontsize=12)
    page.insert_text((120, 80), "»", fontname="F0", fontsize=12)
    doc.save(src)
    doc.close()
    a = Anonymizer(seed="test")
    a.add("org", "ООО «ДСМ»")

    result = anonymize_pdf(src, dst, a)

    assert result.status == "ok"
    doc = pymupdf.open(dst)
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "ДСМ" not in text
    assert "Организация" in text or "Орг." in text
