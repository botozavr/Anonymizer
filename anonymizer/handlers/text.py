"""Обезличивание простых текстовых файлов (.txt, .csv, .md, .log)."""

from __future__ import annotations

from pathlib import Path

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult

TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp1251")


def anonymize_text_file(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    src = Path(src)
    dst = Path(dst)
    raw = src.read_bytes()
    text = None
    for encoding in TEXT_ENCODINGS:
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return HandlerResult(status="unsupported", warnings=["text_encoding_unknown"])
    new_text = anon.anonymize_text(text)
    dst.write_text(new_text, encoding="utf-8")
    return HandlerResult(
        status="ok",
        replacements=1 if new_text != text else 0,
    )
