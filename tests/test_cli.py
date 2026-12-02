import json
from pathlib import Path

from anonymizer.cli import main

GGE = """<?xml version="1.0" encoding="utf-8"?>
<Construction><Name>ООО «Пример-Строй»</Name><Code>ТЦ_20.2.12.03_77_0000000018_21.02.2025_02_2.1</Code></Construction>
"""


def test_cli_anonymizes_tree_and_writes_reports(tmp_path: Path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    (src / "ООО Пример-Строй").mkdir(parents=True)
    (src / "ООО Пример-Строй" / "estimate.gge").write_text(GGE, encoding="utf-8")
    (src / "readme.txt").write_text("ООО «Пример-Строй»", encoding="utf-8")

    code = main(["--src", str(src), "--dst", str(dst), "--force"])

    assert code == 0
    names = [p.relative_to(dst).as_posix() for p in dst.rglob("*") if p.is_file()]
    assert all("Пример-Строй" not in n for n in names)
    gge_name = [n for n in names if n.endswith(".gge")][0]
    text = (dst / gge_name).read_text(encoding="utf-8")
    assert "Пример-Строй" not in text
    assert "0000000018" not in text
    assert (dst / "anonymization_mapping.csv").exists()
    report = json.loads((dst / "report.json").read_text(encoding="utf-8"))
    assert report["files_total"] == 2
    assert report["status_counts"].get("ok") == 2
    text_name = [n for n in names if n.endswith(".txt")][0]
    assert "Пример-Строй" not in (dst / text_name).read_text(encoding="utf-8")


def test_cli_does_not_copy_unsupported_binary_files(tmp_path: Path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "photo.jpg").write_bytes(b"\xff\xd8\xff\xe0real-bytes")
    (src / "readme.txt").write_text("ООО «Пример-Строй»", encoding="utf-8")

    code = main(["--src", str(src), "--dst", str(dst), "--force"])

    assert code == 0
    report = json.loads((dst / "report.json").read_text(encoding="utf-8"))
    assert report["status_counts"].get("unsupported") == 1
    assert report["status_counts"].get("ok") == 1
    assert not any(p.suffix.lower() == ".jpg" for p in dst.rglob("*") if p.is_file())


def test_cli_applies_custom_terms_file(tmp_path: Path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "letter.txt").write_text(
        "Иванов Иван Иванович\nООО «Пример-Строй»\n",
        encoding="utf-8",
    )
    custom = tmp_path / "custom_terms.txt"
    custom.write_text(
        "фио: Иванов Иван Иванович\n"
        "организация: ООО «Пример-Строй»\n",
        encoding="utf-8",
    )

    code = main([
        "--src", str(src),
        "--dst", str(dst),
        "--custom-terms", str(custom),
        "--force",
    ])

    assert code == 0
    output = (dst / "letter.txt").read_text(encoding="utf-8")
    assert "Иванов" not in output
    assert "Пример-Строй" not in output
    assert "Сотрудник 001" in output
    assert "Организация 001" in output
    report = json.loads((dst / "report.json").read_text(encoding="utf-8"))
    assert report["custom_terms"]["count"] == 2
