"""Обезличивание старых .doc: извлечение текста и сохранение в .docx."""

from __future__ import annotations

from pathlib import Path

import docx

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult


def _extract_text(path: Path) -> str:
    import doc2txt

    return doc2txt.extract_text(str(path))


def anonymize_doc(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Antiword/doc2txt читает .doc; результат сохраняется как .docx (формат .doc не пишем)."""
    src = Path(src)
    dst = Path(dst)
    try:
        text = _extract_text(src)
    except Exception as exc:
        return HandlerResult(status="error", warnings=[f"doc_unreadable:{type(exc).__name__}"])
    new_text = anon.anonymize_text(text)
    out = dst.with_suffix(".docx")
    d = docx.Document()
    for line in new_text.splitlines():
        d.add_paragraph(line)
    d.core_properties.author = ""
    d.core_properties.last_modified_by = ""
    d.save(out)
    return HandlerResult(
        status="converted_docx",
        replacements=1 if new_text != text else 0,
        warnings=["doc_converted_to_docx"],
    )
