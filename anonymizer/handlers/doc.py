"""Обезличивание старых .doc: извлечение текста и сохранение в .docx."""

from __future__ import annotations

import re
import struct
from pathlib import Path

import docx

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult

# Оставляем кириллицу, латиницу, цифры и обычную пунктуацию; бинарный мусор
# после текстового диапазона Word отбрасываем.
_ALLOWED_TEXT_RE = re.compile(
    r"[^\u0009\u000a\u000d\u0020-\u007e\u00a0-\u04ff\u2010-\u2027\u2116\u20bd]"
)


def _clean_word_text(text: str) -> str:
    """Убирает управляющие символы Word/WPS и собирает читаемые строки."""
    text = text.replace("\r", "\n").replace("\x0b", "\n").replace("\x07", "\n")
    text = re.sub(r"[\x00-\x08\x0c\x0e-\x1f]", "", text)
    text = _ALLOWED_TEXT_RE.sub("", text)
    lines: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _text_from_worddocument(data: bytes) -> str:
    """Достаёт текст из потока WordDocument по fcMin/fcMac.

    Word может хранить текст как UTF-16LE, так и в 8-битной кодировке.
    Выбираем вариант по числу осмысленных кириллических слов, а не по
    случайным латинским символам в мусорных байтах.
    """
    if len(data) < 0x20:
        return ""
    fc_min, fc_mac = struct.unpack_from("<II", data, 0x18)
    if not (0 < fc_min < fc_mac <= len(data)):
        return ""
    chunk = data[fc_min:fc_mac]

    utf16 = chunk.decode("utf-16le", errors="ignore")
    cp1251 = chunk.decode("cp1251", errors="ignore")

    def score(value: str) -> int:
        cyrillic = len(re.findall(r"[А-Яа-яЁё]", value))
        latin = len(re.findall(r"[A-Za-z]", value))
        words = len(re.findall(r"[А-Яа-яЁё]{2,}", value))
        controls = len(re.findall(r"[\x00-\x08\x0c\x0e-\x1f]", value))
        return cyrillic * 3 + words * 2 + latin - controls * 5

    text = utf16 if score(utf16) >= score(cp1251) else cp1251
    return _clean_word_text(text)


def _extract_text_ole(path: Path) -> str:
    """Читает WordDocument из OLE-контейнера без antiword."""
    import olefile

    ole = olefile.OleFileIO(str(path))
    try:
        if not ole.exists("WordDocument"):
            raise RuntimeError("в OLE-файле нет потока WordDocument")
        data = ole.openstream("WordDocument").read()
    finally:
        ole.close()
    text = _text_from_worddocument(data)
    if not text.strip():
        raise RuntimeError("не удалось извлечь текст из WordDocument")
    return text


def _extract_text(path: Path) -> str:
    """Читает текст из OLE-потока WordDocument без GPL-утилит."""
    return _extract_text_ole(path)


def anonymize_doc(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Читает .doc через OLE WordDocument; результат сохраняется как .docx."""
    src = Path(src)
    dst = Path(dst)
    try:
        text = _extract_text(src)
    except Exception as exc:
        return HandlerResult(
            status="error",
            warnings=[f"doc_unreadable:{type(exc).__name__}: {exc}"],
        )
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
