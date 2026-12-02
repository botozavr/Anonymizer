from pathlib import Path

from lxml import etree

from anonymizer.core import Anonymizer
from anonymizer.handlers.gge import anonymize_gge

SAMPLE = """<?xml version="1.0" encoding="utf-8"?>
<Construction>
  <Meta><Soft><Name>ГРАНД-Смета</Name><Version>2025.2 (сборка 15.2.4)</Version></Soft></Meta>
  <Num>ЛСР-01-01-03(1)</Num>
  <Name>Капитальный ремонт в г. Примерск</Name>
  <Object><Name>Дорога у ООО «Пример-Строй»</Name></Object>
  <Rows>
    <Row>
      <Code>ТЦ_20.2.12.03_77_0000000018_21.02.2025_02_2.1</Code>
      <Name>Труба гофрированная Промрукав</Name>
      <Price>695.26</Price>
    </Row>
  </Rows>
</Construction>
"""


def test_gge_replaces_codes_names_and_keeps_structure(tmp_path: Path):
    src = tmp_path / "in.gge"
    dst = tmp_path / "out.gge"
    src.write_text(SAMPLE, encoding="utf-8")
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("org", "Промрукав")
    a.add("inn", "0000000018")

    result = anonymize_gge(src, dst, a)

    assert result.status == "ok"
    text = dst.read_text(encoding="utf-8")
    assert "0000000018" not in text
    assert "Пример-Строй" not in text
    assert "Промрукав" not in text
    assert "ТЦ_20.2.12.03_77_" in text
    root = etree.parse(str(dst)).getroot()
    assert root.findtext("Meta/Soft/Name") == "ГРАНД-Смета"
    assert root.findtext("Rows/Row/Price") == "695.26"
