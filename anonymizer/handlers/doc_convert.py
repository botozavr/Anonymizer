"""Конвертация старого .doc в .docx с сохранением структуры.

Word/WPS COM используется только на Windows и только если соответствующее
приложение установлено у пользователя. LibreOffice ищется в PATH и стандартных
каталогах. Если конвертера нет, вызывающий код откатывается на извлечение
текста из OLE-потока.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WORD_FORMAT_DOCX = 16  # wdFormatXMLDocument
COM_PROGIDS = ("Word.Application", "KWps.Application", "Wps.Application")
LIBREOFFICE_NAMES = ("soffice", "libreoffice")
LIBREOFFICE_PATHS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
)


def _powershell_path() -> str | None:
    if os.name != "nt":
        return None
    return shutil.which("powershell") or shutil.which("powershell.exe") or (
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    )


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _word_com_script(src: Path, dst: Path, progid: str) -> str:
    return f"""$ErrorActionPreference = 'Stop'
$src = {_ps_quote(str(src))}
$dst = {_ps_quote(str(dst))}
$word = $null
try {{
  $word = New-Object -ComObject {progid}
  $word.Visible = $false
  $word.DisplayAlerts = 0
  try {{ $word.AutomationSecurity = 3 }} catch {{}}
  try {{ $word.Options.UpdateLinksAtOpen = $false }} catch {{}}
  $doc = $word.Documents.Open($src, $false, $true, $false)
  try {{
    try {{ $doc.SaveAs2($dst, {WORD_FORMAT_DOCX}) }}
    catch {{ $doc.SaveAs($dst, {WORD_FORMAT_DOCX}) }}
  }} finally {{
    $doc.Close(0)
  }}
}} finally {{
  if ($null -ne $word) {{ $word.Quit() }}
}}
"""


def _convert_with_com(src: Path, dst_dir: Path, progid: str) -> tuple[Path | None, str | None]:
    powershell = _powershell_path()
    if not powershell:
        return None, "powershell не найден"
    out = dst_dir / f"converted_{progid.replace('.', '_')}.docx"
    script_path = dst_dir / f"convert_{progid.replace('.', '_')}.ps1"
    # UTF-8 с BOM: Windows PowerShell 5.1 иначе может испортить кириллицу.
    script_path.write_text(_word_com_script(src, out, progid), encoding="utf-8-sig")
    try:
        result = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip().splitlines()
            return None, message[-1] if message else f"код {result.returncode}"
        if not out.is_file() or out.stat().st_size == 0:
            return None, "COM не создал .docx"
        if out.read_bytes()[:4] != b"PK\x03\x04":
            return None, "COM сохранил не .docx"
        return out, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    finally:
        try:
            script_path.unlink()
        except OSError:
            pass


def _libreoffice_path() -> str | None:
    for name in LIBREOFFICE_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for candidate in LIBREOFFICE_PATHS:
        if Path(candidate).is_file():
            return candidate
    return None


def _convert_with_libreoffice(src: Path, dst_dir: Path) -> tuple[Path | None, str | None]:
    soffice = _libreoffice_path()
    if not soffice:
        return None, "LibreOffice не найден"
    out = dst_dir / f"{src.stem}.docx"
    try:
        result = subprocess.run(
            [
                soffice,
                "--headless",
                "--norestore",
                "--convert-to",
                "docx",
                "--outdir",
                str(dst_dir),
                str(src),
            ],
            capture_output=True,
            text=True,
            timeout=240,
        )
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip().splitlines()
            return None, message[-1] if message else f"код {result.returncode}"
        if not out.is_file() or out.stat().st_size == 0:
            return None, "LibreOffice не создал .docx"
        return out, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def convert_doc_to_docx(src: Path, dst_dir: Path) -> tuple[Path | None, str | None, list[str]]:
    """Пробует Word/WPS COM, затем LibreOffice. Возвращает путь и имя конвертера."""
    src = Path(src)
    dst_dir = Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    if os.name == "nt":
        for progid in COM_PROGIDS:
            converted, error = _convert_with_com(src, dst_dir, progid)
            if converted is not None:
                return converted, f"com:{progid}", errors
            errors.append(f"{progid}: {error}")

    converted, error = _convert_with_libreoffice(src, dst_dir)
    if converted is not None:
        return converted, "libreoffice", errors
    errors.append(f"libreoffice: {error}")
    return None, None, errors
