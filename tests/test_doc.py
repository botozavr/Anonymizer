from pathlib import Path
import struct

import docx

from anonymizer.core import Anonymizer
from anonymizer.handlers import doc as doc_handler


def test_doc_falls_back_to_docx_with_anonymized_text(tmp_path: Path, monkeypatch):
    src = tmp_path / "in.doc"
    src.write_bytes(b"dummy")
    dst = tmp_path / "out.doc"
    text = "Поставщик: ООО «Пример-Строй»\nИНН 0000000018\n"
    monkeypatch.setattr(doc_handler, "_extract_text", lambda _p: text)
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    a.add("inn", "0000000018")

    result = doc_handler.anonymize_doc(src, dst, a)

    assert result.status == "converted_docx"
    out_docx = dst.with_suffix(".docx")
    assert out_docx.exists()
    d = docx.Document(out_docx)
    full = "\n".join(p.text for p in d.paragraphs)
    assert "Пример-Строй" not in full
    assert "0000000018" not in full
    assert "Организация 001" in full


def test_worddocument_text_fallback_for_wps_stream():
    text = "Поставщик: ООО «Пример-Строй»\rИНН 0000000018"
    encoded = text.encode("utf-16le")
    data = bytearray(0x20 + len(encoded))
    struct.pack_into("<II", data, 0x18, 0x20, 0x20 + len(encoded))
    data[0x20:] = encoded
    assert doc_handler._text_from_worddocument(bytes(data)) == (
        "Поставщик: ООО «Пример-Строй»\nИНН 0000000018"
    )
