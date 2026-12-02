import zipfile
from pathlib import Path
from urllib.parse import quote

import pymupdf
from lxml import etree

from anonymizer.core import Anonymizer
from anonymizer.handlers.gsfx import _replace_attachment_refs, anonymize_gsfx

DATA_XML = """<?xml version="1.0" encoding="windows-1251"?>
<Document ProgramVersion="15.2.4.53070" Generator="GrandSmeta">
  <Properties Object="Капитальный ремонт в г. Примерск" Constr="Капитальный ремонт в г. Примерск"/>
  <GsDocSignatures>
    <Item Caption="Составил" Value="Иванов И.И."/>
  </GsDocSignatures>
  <Counterparties>
    <Counterparty Caption="ООО «Пример-Строй»" INN="0000000018" KPP="000000001"
      Address="г. Примерск, ул. Демонстрационная, д. 1" Email="user@example.org"
      Url="https://example.org" DefaultStorageAddress="г. Примерск (7 км)" AdmRegionCode="99"/>
  </Counterparties>
  <Position SysID="1" Caption="Труба гофрированная" Number="1" Units="м">
    <Items>
      <Item Caption="Труба гофрированная Пример-Строй" Number="1" Units="м" Supplier="1"
        OptPrice="695,26" PriceObosn="01-20-2-01-0152" Comment="Прайс №2.1">
        <Auto Distance="7"/>
        <Hyperlinks>
          <Item Caption="01 ООО Пример-Строй.pdf" URL="grand://this/%24%7BAttachments%7D/01%20%D0%9E%D0%9E%D0%9E%20%D0%A0%D0%BE%D0%BC%D0%B0%D1%88%D0%BA%D0%B0.pdf"/>
        </Hyperlinks>
      </Item>
    </Items>
  </Position>
  <Binary Guid="{AAAA}" Filename="01 ООО Пример-Строй.pdf" Size="1000" OriginalCaption="01 ООО Пример-Строй.pdf"/>
</Document>
"""


def _make_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), "ООО «Пример-Строй» ИНН 0000000018", fontsize=10)
    doc.save(path)
    doc.close()


def _make_gsfx(path: Path) -> None:
    pdf_path = path.parent / "attachment.pdf"
    _make_pdf(pdf_path)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Properties.txt", "DocType=sdtMarketAnalysis\nGsmetaVersion=15.2.4.53070\nAttribs.ObjName=Капитальный ремонт в г. Примерск\n".encode("cp1251"))
        z.writestr("Data.xml", DATA_XML.encode("cp1251"))
        z.writestr("Attachments/{AAAA}/01 ООО Пример-Строй.pdf", pdf_path.read_bytes())


def test_gsfx_anonymizes_xml_attachments_and_links(tmp_path: Path):
    src = tmp_path / "in.gsfx"
    dst = tmp_path / "out.gsfx"
    _make_gsfx(src)
    a = Anonymizer(seed="test")

    result = anonymize_gsfx(src, dst, a)

    assert result.status == "ok"
    with zipfile.ZipFile(dst) as z:
        names = z.namelist()
        data = z.read("Data.xml").decode("cp1251")
        props = z.read("Properties.txt").decode("cp1251")
        assert "0000000018" not in data
        assert "Пример-Строй" not in data
        assert "user@example.org" not in data
        assert "https://example.org" not in data
        assert "01 ООО Пример-Строй.pdf" not in data
        assert "Пример-Строй" not in props
        root = etree.fromstring(z.read("Data.xml"))
        cp = root.find(".//Counterparty")
        assert cp.get("Caption").startswith("Организация")
        assert len(cp.get("INN")) == 10
        assert cp.get("KPP").isdigit() and len(cp.get("KPP")) == 9
        assert cp.get("Email", "").endswith("@example.invalid")
        sign = root.find(".//GsDocSignatures/Item")
        assert "Иванов" not in sign.get("Value")
        href = root.find(".//Hyperlinks/Item")
        assert "Пример-Строй" not in href.get("URL", "")
        binary = root.find(".//Binary")
        new_name = binary.get("Filename")
        assert new_name.startswith("attachment_")
        assert f"Attachments/{{AAAA}}/{new_name}" in names
        attachment_names = [n for n in names if n.startswith("Attachments/")]
        assert len(attachment_names) == 1
        pdf = z.read(attachment_names[0])
        pdf_doc = pymupdf.open(stream=pdf, filetype="pdf")
        text = "".join(page.get_text() for page in pdf_doc)
        pdf_doc.close()
        assert "Пример-Строй" not in text
        assert "0000000018" not in text


def test_attachment_refs_with_unencoded_parentheses():
    old = "01.1 ООО Тест (тест) 24.02.25.pdf"
    url = "grand://this/x/" + quote(old, safe="/()")
    assert _replace_attachment_refs(url, {old: "attachment_001.pdf"}) == (
        "grand://this/x/attachment_001.pdf"
    )
