import zipfile
from pathlib import Path

from anonymizer.core import Anonymizer
from anonymizer.handlers.zip import anonymize_zip

GGE = """<?xml version="1.0" encoding="utf-8"?>
<Construction><Name>ООО «Пример-Строй»</Name><Code>ТЦ_20.2.12.03_77_0000000018_21.02.2025_02_2.1</Code></Construction>
"""


def test_zip_recursively_anonymizes_inner_files(tmp_path: Path):
    src = tmp_path / "in.zip"
    dst = tmp_path / "out.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("inner/ООО Пример-Строй.gge", GGE)
        z.writestr("readme.txt", "ООО «Пример-Строй»")
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")

    result = anonymize_zip(src, dst, a)

    assert result.status == "ok"
    with zipfile.ZipFile(dst) as z:
        names = z.namelist()
        assert all("Пример-Строй" not in n for n in names)
        gge_name = [n for n in names if n.endswith(".gge")][0]
        text = z.read(gge_name).decode("utf-8")
        assert "Пример-Строй" not in text
        assert "0000000018" not in text
        assert "readme.txt" in names
