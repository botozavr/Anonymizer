"""Обезличивание .gge — XML-экспорта «ГРАНД-Сметы»."""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult


def anonymize_xml_tree(tree: etree._ElementTree, anon: Anonymizer) -> int:
    """Заменяет текст и значения атрибутов во всём XML-дереве."""
    replacements = 0
    root = tree.getroot()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr, value in list(el.attrib.items()):
            if not isinstance(value, str):
                continue
            new_value = anon.anonymize_text(value)
            if new_value != value:
                el.set(attr, new_value)
                replacements += 1
        if el.text:
            new_text = anon.anonymize_text(el.text)
            if new_text != el.text:
                el.text = new_text
                replacements += 1
        if el.tail:
            new_tail = anon.anonymize_text(el.tail)
            if new_tail != el.tail:
                el.tail = new_tail
                replacements += 1
    return replacements


def anonymize_gge(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Читает .gge как XML, заменяет имена/ИНН и сохраняет UTF-8."""
    src = Path(src)
    dst = Path(dst)
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
    tree = etree.parse(str(src), parser)
    replacements = anonymize_xml_tree(tree, anon)
    tree.write(
        str(dst),
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=False,
    )
    return HandlerResult(status="ok", replacements=replacements)
