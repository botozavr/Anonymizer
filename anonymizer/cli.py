"""CLI обезличивания: обход источника, сбор словаря, обработка файлов."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from anonymizer.collect import collect_terms
from anonymizer.core import Anonymizer
from anonymizer.custom import load_custom_terms
from anonymizer.handlers.base import HandlerResult
from anonymizer.handlers.doc import anonymize_doc
from anonymizer.handlers.docx import anonymize_docx
from anonymizer.handlers.gge import anonymize_gge
from anonymizer.handlers.gsfx import anonymize_gsfx
from anonymizer.handlers.pdf import anonymize_pdf, placeholder_pdf_bytes
from anonymizer.handlers.text import anonymize_text_file
from anonymizer.handlers.xls import anonymize_xls
from anonymizer.handlers.xlsx import anonymize_xlsx
from anonymizer.handlers.zip import anonymize_zip

HANDLERS = {
    ".xlsx": anonymize_xlsx,
    ".xlsm": anonymize_xlsx,
    ".xls": anonymize_xls,
    ".docx": anonymize_docx,
    ".doc": anonymize_doc,
    ".pdf": anonymize_pdf,
    ".gsfx": anonymize_gsfx,
    ".gge": anonymize_gge,
    ".zip": anonymize_zip,
    ".txt": anonymize_text_file,
    ".csv": anonymize_text_file,
    ".md": anonymize_text_file,
    ".log": anonymize_text_file,
}


def _safe_rel(rel: Path, anon: Anonymizer) -> Path:
    parts = [anon.anonymize_text(part) for part in rel.parts]
    return Path(*parts)


def _unique_path(path: Path, used: set[Path]) -> Path:
    if path not in used:
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if candidate not in used:
            return candidate
        n += 1


def _write_mapping(path: Path, anon: Anonymizer) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["category", "real", "fake"])
        for category, real, fake in sorted(anon.mapping_rows()):
            writer.writerow([category, real, fake])


def _write_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def _iter_files(src: Path, include: list[str], exclude: list[str]):
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(src)
            rel_str = rel.as_posix()
            if include and not any(Path(rel_str).match(p) for p in include):
                continue
            if exclude and any(Path(rel_str).match(p) for p in exclude):
                continue
            yield path, rel


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="anonymizer",
        description="Обезличивание документов: xlsx/xls/doc/docx/pdf/gsfx/gge/zip.",
    )
    p.add_argument("--src", required=True, help="каталог-источник (только чтение)")
    p.add_argument("--dst", required=True, help="каталог для обезличенных копий")
    p.add_argument("--seed", default="anonymizer", help="детерминированный seed псевдонимов")
    p.add_argument("--include", action="append", default=[], help="glob-фильтр, можно несколько")
    p.add_argument("--exclude", action="append", default=[], help="glob-исключение, можно несколько")
    p.add_argument("--mapping", default=None, help="CSV со словарём замен (по умолчанию в dst)")
    p.add_argument("--report", default=None, help="JSON-отчёт (по умолчанию в dst)")
    p.add_argument(
        "--custom-terms",
        default=None,
        help="текстовый файл с дополнительными значениями для замены",
    )
    p.add_argument("--dry-run", action="store_true", help="только собрать словарь и показать счётчики")
    p.add_argument("--collect-only", action="store_true", help="то же, что --dry-run")
    p.add_argument("--max-files", type=int, default=0, help="ограничить число файлов (для тестов)")
    p.add_argument("--force", action="store_true", help="разрешить непустой dst")
    p.add_argument("--verbose", action="store_true", help="печатать каждый файл")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    src = Path(args.src).expanduser().resolve()
    dst = Path(args.dst).expanduser().resolve()
    if not src.is_dir():
        print(f"Источник не найден: {src}", file=sys.stderr)
        return 2
    if dst == src or src in dst.parents:
        print("dst не должен совпадать с src или лежать внутри него", file=sys.stderr)
        return 2
    if dst.exists() and any(dst.iterdir()) and not args.force:
        print(f"dst не пуст: {dst}. Укажите --force или другой каталог.", file=sys.stderr)
        return 2
    dst.mkdir(parents=True, exist_ok=True)
    mapping_path = Path(args.mapping) if args.mapping else dst / "anonymization_mapping.csv"
    report_path = Path(args.report) if args.report else dst / "report.json"
    custom_path = Path(args.custom_terms).expanduser().resolve() if args.custom_terms else None
    if custom_path is None:
        candidate = Path.cwd() / "custom_terms.txt"
        if candidate.is_file():
            custom_path = candidate.resolve()

    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    anon = Anonymizer(seed=args.seed)
    print("Сбор словаря из источника...", file=sys.stderr)
    collect_terms(src, anon)
    custom_count, custom_warnings = load_custom_terms(custom_path, anon)
    if custom_count:
        print(f"Свои значения: {custom_count}", file=sys.stderr)
    for warning in custom_warnings:
        print(f"Свои значения: {warning}", file=sys.stderr)
    categories = Counter(category for category, _real, _fake in anon.mapping_rows())
    print(
        "Словарь: "
        + ", ".join(f"{k}={v}" for k, v in sorted(categories.items())),
        file=sys.stderr,
    )
    _write_mapping(mapping_path, anon)
    if args.dry_run or args.collect_only:
        print(f"Dry-run. Словарь сохранён: {mapping_path}", file=sys.stderr)
        return 0

    files = list(_iter_files(src, args.include, args.exclude))
    if custom_path is not None:
        files = [(path, rel) for path, rel in files if path.resolve() != custom_path]
    if args.max_files:
        files = files[: args.max_files]
    items: list[dict] = []
    counts = Counter()
    replacements_total = 0
    used_paths: set[Path] = set()
    for idx, (path, rel) in enumerate(files, 1):
        suffix = path.suffix.lower()
        handler = HANDLERS.get(suffix)
        out_rel = _safe_rel(rel, anon)
        if suffix == ".doc":
            out_rel = out_rel.with_suffix(".docx")
        out_rel = _unique_path(out_rel, used_paths)
        out_path = dst / out_rel
        used_paths.add(out_rel)
        result = HandlerResult(status="unsupported", warnings=["unsupported_file_type"])
        try:
            if handler is not None:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                result = handler(path, out_path, anon)
                if result.status == "skipped_scan":
                    out_path.write_bytes(
                        placeholder_pdf_bytes(
                            "Файл не обезличен: скан без текстового слоя. Требуется OCR."
                        )
                    )
                    result = HandlerResult(
                        status="placeholder",
                        replacements=result.replacements,
                        warnings=result.warnings,
                    )
                elif result.status == "error":
                    if out_path.exists():
                        out_path.unlink()
                elif result.status == "converted_docx":
                    # Файл уже записан с расширением .docx.
                    pass
        except Exception as exc:  # noqa: BLE001 - отчёт должен пережить один битый файл
            result = HandlerResult(status="error", warnings=[f"{type(exc).__name__}: {exc}"])
            if out_path.exists():
                out_path.unlink()
        counts[result.status] += 1
        replacements_total += result.replacements
        items.append(
            {
                "src": rel.as_posix(),
                "dst": out_rel.as_posix(),
                "status": result.status,
                "replacements": result.replacements,
                "warnings": result.warnings,
            }
        )
        if args.verbose:
            print(f"[{idx}/{len(files)}] {result.status}: {rel.as_posix()}", file=sys.stderr)

    report = {
        "source": str(src),
        "dest": str(dst),
        "started": started,
        "finished": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "category_counts": dict(sorted(categories.items())),
        "custom_terms": {
            "path": str(custom_path) if custom_path else None,
            "count": custom_count,
            "warnings": custom_warnings,
        },
        "files_total": len(files),
        "status_counts": dict(sorted(counts.items())),
        "replacements": replacements_total,
        "items": items,
    }
    _write_report(report_path, report)
    print(
        f"Готово: файлов {len(files)}, замен {replacements_total}, статусы {dict(counts)}",
        file=sys.stderr,
    )
    print(f"Словарь: {mapping_path}", file=sys.stderr)
    print(f"Отчёт: {report_path}", file=sys.stderr)
    return 0 if counts.get("error", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
