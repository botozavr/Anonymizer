"""Обезличивание zip-архивов с рекурсивной обработкой вложений."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult
from anonymizer.handlers.gge import anonymize_gge
from anonymizer.handlers.gsfx import anonymize_gsfx
from anonymizer.handlers.pdf import anonymize_pdf
from anonymizer.handlers.text import anonymize_text_file
from anonymizer.handlers.xlsx import anonymize_xlsx

SUPPORTED = {
    ".gge": anonymize_gge,
    ".gsfx": anonymize_gsfx,
    ".pdf": anonymize_pdf,
    ".xlsx": anonymize_xlsx,
    ".xlsm": anonymize_xlsx,
    ".txt": anonymize_text_file,
    ".csv": anonymize_text_file,
    ".md": anonymize_text_file,
}


def anonymize_zip(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Распаковывает архив во временный каталог, обрабатывает известные типы и собирает заново."""
    src = Path(src)
    dst = Path(dst)
    replacements = 0
    warnings: list[str] = []
    with zipfile.ZipFile(src) as zin:
        with tempfile.TemporaryDirectory(prefix="zip_", dir=str(dst.parent)) as tmp:
            tmpdir = Path(tmp)
            out_members: list[tuple[str, bytes]] = []
            for idx, info in enumerate(zin.infolist()):
                name = info.filename
                if name.endswith("/"):
                    out_members.append((name, b""))
                    continue
                data = zin.read(name)
                ext = os.path.splitext(name)[1].lower()
                handler = SUPPORTED.get(ext)
                if handler is None:
                    warnings.append(f"skipped_unsupported:{name}")
                    continue
                src_path = tmpdir / f"src_{idx}{ext}"
                dst_path = tmpdir / f"dst_{idx}{ext}"
                src_path.write_bytes(data)
                result = handler(src_path, dst_path, anon)
                warnings.extend(result.warnings)
                if result.status == "ok":
                    replacements += result.replacements
                    out_members.append((anon.anonymize_text(name), dst_path.read_bytes()))
                else:
                    warnings.append(f"skipped:{name}:{result.status}")
            with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
                for name, data in out_members:
                    zout.writestr(name, data)
    return HandlerResult(status="ok", replacements=replacements, warnings=warnings)
