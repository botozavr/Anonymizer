"""Обезличивание .xlsx: значения, комментарии, ссылки, свойства книги."""

from __future__ import annotations

from pathlib import Path

import openpyxl
from openpyxl.worksheet.hyperlink import Hyperlink

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult


def _anonymize_comment(cell, anon: Anonymizer) -> int:
    comment = cell.comment
    if comment is None:
        return 0
    changed = 0
    if comment.text:
        new_text = anon.anonymize_text(comment.text)
        if new_text != comment.text:
            comment.text = new_text
            changed += 1
    if comment.author:
        new_author = anon.anonymize_text(comment.author)
        if new_author != comment.author:
            comment.author = new_author
            changed += 1
    return changed


def _anonymize_hyperlink(cell, anon: Anonymizer) -> int:
    link = cell.hyperlink
    if link is None:
        return 0
    changed = 0
    target = getattr(link, "target", None)
    if target:
        new_target = anon.anonymize_text(target)
        if new_target != target:
            cell.hyperlink = Hyperlink(ref=cell.coordinate, target=new_target)
            changed += 1
    location = getattr(link, "location", None)
    if location:
        new_location = anon.anonymize_text(location)
        if new_location != location:
            base = cell.hyperlink
            cell.hyperlink = Hyperlink(
                ref=cell.coordinate,
                target=getattr(base, "target", None),
                location=new_location,
            )
            changed += 1
    return changed


def _anonymize_properties(wb, anon: Anonymizer) -> int:
    changed = 0
    props = wb.properties
    for attr in (
        "creator",
        "lastModifiedBy",
        "title",
        "subject",
        "description",
        "keywords",
        "category",
    ):
        value = getattr(props, attr, None)
        if isinstance(value, str) and value:
            new_value = anon.anonymize_text(value)
            if new_value != value:
                setattr(props, attr, new_value)
                changed += 1
    return changed


def _unique_title(title: str, used: set[str]) -> str:
    title = title[:31] or "Лист"
    candidate = title
    n = 2
    while candidate in used:
        suffix = f"_{n}"
        candidate = title[: 31 - len(suffix)] + suffix
        n += 1
    return candidate


def anonymize_xlsx(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Читает книгу, заменяет строковые значения и сохраняет без потери формул/стилей."""
    src = Path(src)
    dst = Path(dst)
    keep_vba = src.suffix.lower() == ".xlsm"
    wb = openpyxl.load_workbook(src, data_only=False, keep_vba=keep_vba)
    replacements = 0
    try:
        replacements += _anonymize_properties(wb, anon)
        used_titles: set[str] = set()
        for ws in wb.worksheets:
            new_title = anon.anonymize_text(ws.title)
            if new_title != ws.title:
                ws.title = _unique_title(new_title, used_titles)
                replacements += 1
            used_titles.add(ws.title)

            for row in ws.iter_rows():
                for cell in row:
                    value = cell.value
                    if isinstance(value, str):
                        # Формулы не трогаем: замена внутри формулы может её сломать.
                        if not value.startswith("="):
                            new_value = anon.anonymize_text(value)
                            if new_value != value:
                                cell.value = new_value
                                replacements += 1
                    replacements += _anonymize_comment(cell, anon)
                    replacements += _anonymize_hyperlink(cell, anon)
        wb.save(dst)
    finally:
        wb.close()
    return HandlerResult(status="ok", replacements=replacements)
