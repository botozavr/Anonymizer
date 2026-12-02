"""Обезличивание старых .xls с сохранением оформления через xlutils.copy."""

from __future__ import annotations

from pathlib import Path

import xlrd
import xlwt
from xlutils.copy import copy

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult


def _replace_text_cell(ws: xlwt.Worksheet, row: int, col: int, value: str, wb: xlwt.Workbook) -> bool:
    """Меняет текст ячейки, не трогая её XF-стиль (шрифт, заливку, рамки)."""
    try:
        cell = ws._Worksheet__rows[row]._Row__cells[col]
    except (AttributeError, KeyError):
        return False
    if isinstance(cell, xlwt.Cell.StrCell):
        cell.sst_idx = wb.add_str(value)
        return True
    return False


def _plain_copy(src: Path, dst: Path, anon: Anonymizer) -> tuple[int, list[str]]:
    """Аварийный путь для старых BIFF, где xlutils не умеет читать стили."""
    book = xlrd.open_workbook(str(src))
    out = xlwt.Workbook(encoding="utf-8")
    replacements = 0
    for sheet in book.sheets():
        ws = out.add_sheet(sheet.name)
        for r in range(sheet.nrows):
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                value = cell.value
                if cell.ctype == xlrd.XL_CELL_TEXT:
                    new_value = anon.anonymize_text(value)
                    if new_value != value:
                        replacements += 1
                    value = new_value
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate_as_datetime(cell.value, book.datemode)
                    except Exception:
                        pass
                ws.write(r, c, value)
    out.save(str(dst))
    return replacements, ["xls_formatting_lost"]


def _restore_layout(sheet: xlrd.sheet.Sheet, ws: xlwt.Worksheet, warnings: list[str]) -> None:
    """xlutils теряет ширины колонок и высоты строк — возвращаем их из исходника."""
    for col, info in sheet.colinfo_map.items():
        try:
            target = ws.col(col)
            target.width = info.width
            target.hidden = bool(info.hidden)
            target.level = info.outline_level
            target.collapse = bool(info.collapsed)
            target.best_fit = bool(getattr(info, "bit1_flag", 0))
            target.user_set = True
        except Exception:
            warnings.append("xls_column_width_not_restored")
    for row, info in sheet.rowinfo_map.items():
        if not getattr(info, "__dict__", None):
            continue
        try:
            target_row = ws.row(row)
            if hasattr(info, "height"):
                target_row.height = info.height
            if hasattr(info, "height_mismatch"):
                target_row.height_mismatch = bool(info.height_mismatch)
            if hasattr(info, "hidden"):
                target_row.hidden = bool(info.hidden)
            if hasattr(info, "outline_level"):
                target_row.level = info.outline_level
            if hasattr(info, "collapsed"):
                target_row.collapse = bool(info.collapsed)
        except Exception:
            warnings.append("xls_row_height_not_restored")


def anonymize_xls(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    src = Path(src)
    dst = Path(dst)
    warnings: list[str] = []
    try:
        book = xlrd.open_workbook(str(src), formatting_info=True)
        out = copy(book)
        replacements = 0
        used_names: set[str] = set()
        for sheet_index, sheet in enumerate(book.sheets()):
            ws = out.get_sheet(sheet_index)
            _restore_layout(sheet, ws, warnings)
            new_name = anon.anonymize_text(ws.name)
            if new_name != ws.name:
                candidate = new_name
                n = 2
                while candidate in used_names:
                    candidate = f"{new_name}_{n}"
                    n += 1
                try:
                    ws.name = candidate
                except Exception:
                    warnings.append("xls_sheet_name_not_changed")
            used_names.add(ws.name)
            for r in range(sheet.nrows):
                for c in range(sheet.ncols):
                    cell = sheet.cell(r, c)
                    if cell.ctype != xlrd.XL_CELL_TEXT:
                        continue
                    new_value = anon.anonymize_text(cell.value)
                    if new_value == cell.value:
                        continue
                    if _replace_text_cell(ws, r, c, new_value, out):
                        replacements += 1
                    else:
                        # Rich text или нестандартная ячейка: пишем значение с потерей
                        # только её локального стиля, остальная книга не страдает.
                        ws.write(r, c, new_value)
                        replacements += 1
                        warnings.append("xls_individual_cell_style_lost")
        out.save(str(dst))
        return HandlerResult(status="ok", replacements=replacements, warnings=warnings)
    except Exception as exc:  # noqa: BLE001 - старые/битые .xls должны попасть в отчёт
        if dst.exists():
            dst.unlink()
        try:
            replacements, fallback_warnings = _plain_copy(src, dst, anon)
        except Exception:
            raise exc from None
        return HandlerResult(
            status="ok",
            replacements=replacements,
            warnings=fallback_warnings + [f"xls_formatting_info_failed: {type(exc).__name__}"],
        )
