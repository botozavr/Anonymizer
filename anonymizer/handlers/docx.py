"""Обезличивание .docx через правку XML внутри zip-контейнера."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult

WORD_PARTS = ("word/document.xml", "word/header", "word/footer", "word/footnotes.xml", "word/endnotes.xml", "word/comments.xml")
PROPS_PARTS = ("docProps/core.xml", "docProps/app.xml")
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _anonymize_element_tree(root: etree._Element, anon: Anonymizer) -> int:
    replacements = 0
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr, value in list(el.attrib.items()):
            if isinstance(value, str):
                new_value = anon.anonymize_text(value)
                if new_value != value:
                    el.set(attr, new_value)
                    replacements += 1
        if el.text:
            new_text = anon.anonymize_text(el.text)
            if new_text != el.text:
                el.text = new_text
                replacements += 1
    return replacements


def _anonymize_paragraphs(root: etree._Element, anon: Anonymizer) -> int:
    """Заменяет текст по runs, сохраняя форматирование; склеивает только при разрыве."""
    replacements = 0
    xml_space = "{http://www.w3.org/XML/1998/namespace}space"
    for p in root.iter(f"{{{W_NS}}}p"):
        texts = list(p.iter(f"{{{W_NS}}}t"))
        if not texts:
            continue

        changed = False
        for t in texts:
            old = t.text or ""
            new = anon.anonymize_text(old)
            if new != old:
                t.text = new
                if new != new.strip():
                    t.set(xml_space, "preserve")
                replacements += 1
                changed = True

        joined = "".join(t.text or "" for t in texts)
        if not joined:
            continue
        new_joined = anon.anonymize_text(joined)
        if new_joined == joined:
            continue
        # Термин разорван между runs: сохранить его иначе нельзя, поэтому
        # переносим текст в первый run. Это редкость; обычные runs не трогаем.
        texts[0].text = new_joined
        if new_joined != new_joined.strip():
            texts[0].set(xml_space, "preserve")
        for t in texts[1:]:
            t.text = ""
        if not changed:
            replacements += 1
    return replacements


def _anonymize_part(data: bytes, anon: Anonymizer) -> tuple[bytes, int]:
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
    root = etree.fromstring(data, parser)
    replacements = _anonymize_element_tree(root, anon)
    if root.tag == f"{{{W_NS}}}document" or root.tag == f"{{{W_NS}}}hdr" or root.tag == f"{{{W_NS}}}ftr":
        replacements += _anonymize_paragraphs(root, anon)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), replacements


def anonymize_docx(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    src = Path(src)
    dst = Path(dst)
    replacements = 0
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory(prefix="docx_", dir=str(dst.parent)) as tmp:
        tmp_path = Path(tmp) / "out.docx"
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                name = info.filename
                data = zin.read(name)
                if name in PROPS_PARTS or name.startswith("word/header") or name.startswith("word/footer") or name in WORD_PARTS:
                    try:
                        data, count = _anonymize_part(data, anon)
                        replacements += count
                    except etree.XMLSyntaxError:
                        pass
                new_info = zipfile.ZipInfo(name, date_time=info.date_time)
                new_info.compress_type = zipfile.ZIP_DEFLATED
                new_info.external_attr = info.external_attr
                zout.writestr(new_info, data)
        os.replace(tmp_path, dst)
    return HandlerResult(status="ok", replacements=replacements)
