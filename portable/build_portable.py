#!/usr/bin/env python3
"""Сборка портативного Windows-комплекта для заказчика.

Комплект не требует установки Python: внутри embeddable CPython, зависимости
и папки in/out/private. Собирается на Linux, запускается на Windows x64.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUILD_ROOT = ROOT / "portable" / "build"
DEFAULT_DIST = ROOT / "dist"
PYTHON_VERSION = "3.11.9"
PYTHON_ZIP_NAME = f"python-{PYTHON_VERSION}-embed-amd64.zip"

RUN_BAT = r"""@echo off
setlocal
chcp 65001 >nul
set "HERE=%~dp0"
set "PYTHONPATH=%HERE%app;%HERE%libs"
set "PYTHONIOENCODING=utf-8"
if not exist "%HERE%in" mkdir "%HERE%in"
if not exist "%HERE%out" mkdir "%HERE%out"
if not exist "%HERE%private" mkdir "%HERE%private"
echo Anonymizing files from the "in" folder...
echo License: AGPL-3.0-or-later. See LICENSE_RU.md and LICENSE.
echo.
"%HERE%python\python.exe" -m anonymizer --src "%HERE%in" --dst "%HERE%out" --mapping "%HERE%private\anonymization_mapping.csv" --report "%HERE%private\report.json" --custom-terms "%HERE%private\custom_terms.txt" --force
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo Done. Clean files are in the "out" folder.
  echo Do NOT send the "private" folder: it contains real values.
) else (
  echo Error. Exit code: %RC%. See messages above.
)
pause
exit /b %RC%
"""

README = """ОБЕЗЛИЧИВАНИЕ ДОКУМЕНТОВ
=========================

Как пользоваться
----------------
1. Распакуйте архив в любую папку, например C:\\Anonymizer.
2. Положите свои файлы в папку in. Можно складывать в подпапки.
3. Запустите run.bat двойным щелчком.
4. Готовые обезличенные файлы появятся в папке out с той же структурой папок.

Что отправлять
--------------
Отправляйте только содержимое папки out.
Папку private НЕ отправляйте: в ней лежат служебные файлы, включая
anonymization_mapping.csv с реальными значениями (это ключ к расшифровке).

Что поддерживается
------------------
.xlsx, .xlsm, .xls, .docx, .doc (сохраняется как .docx), .pdf, .gsfx, .gge, .zip.
Форматирование Excel сохраняется, включая ширины колонок и объединённые ячейки.
Цены, количества и даты не меняются.
Сканы PDF без текстового слоя заменяются заглушкой: для них нужен OCR.
Файлы других типов в out не попадают: они перечислены в private\\report.json
со статусом unsupported.

Что заменяется
--------------
Организации -> Организация 001, 002, ...
ФИО -> Сотрудник 001, ...
Города -> Город 001, ...; регионы -> Регион 001, ...; адреса -> Адрес 001, ...
ИНН, КПП, ОГРН -> псевдо-реквизиты с корректной контрольной суммой.
E-mail -> org001@example.invalid; сайты -> https://org001.example.invalid;
телефоны -> +7 000 000-00-01.
Названия файлов и папок тоже обезличиваются.
Одно и то же значение во всех файлах получает один и тот же псевдоним.

Свои значения
-------------
Если после прогона что-то не заменилось, откройте файл

    private\\custom_terms.txt

и добавьте строки, например:

    фио: Иванов Иван Иванович
    организация: ООО «Пример-Строй»
    город: г. Примерск

Затем запустите run.bat снова. Файл private не отправляйте.

Файлы .doc
----------
Для сохранения структуры .doc нужен установленный Microsoft Word, WPS Office
или LibreOffice. Программа сама конвертирует .doc в .docx и обезличивает его.
Если ни одной из этих программ нет, .doc будет сохранён только текстом, без
таблиц и оформления; в отчёте появится doc_structure_not_preserved.

Данные и лицензия
-----------------
Программа работает локально: не обращается к сети и не отправляет файлы
разработчику. Все документы остаются на вашем компьютере.
Лицензия: AGPL-3.0-or-later. Полный текст — LICENSE; кратко — LICENSE_RU.md.
Исходный код — в папке app и на странице, указанной в SOURCE_CODE.md.

Если что-то пошло не так
-------------------------
- Закройте открытые Excel/Word файлы.
- Проверьте, что путь к папке не слишком длинный и в нём нет символа ';'.
- Файлы, которые не удалось обработать, перечислены в private\\report.json.
"""


def _find_one(patterns: list[str], roots: list[Path]) -> Path:
    for pattern in patterns:
        for root in roots:
            if not root.exists():
                continue
            matches = sorted(root.glob(pattern))
            if matches:
                return matches[0]
    raise FileNotFoundError(f"не найден файл: {patterns} в {roots}")


def _extract_zip(path: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(dst)


def _extract_wheel(path: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(dst)


def _copy_package_from_sdist(path: Path, package: str, dst: Path, tmp: Path) -> None:
    tmp.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path) as tf:
        tf.extractall(tmp)
    matches = sorted(tmp.glob(f"*/{package}"))
    if not matches:
        raise FileNotFoundError(f"в {path} нет пакета {package}")
    shutil.copytree(matches[0], dst / package, dirs_exist_ok=True)


def _write_python_pth(python_dir: Path) -> None:
    pth = python_dir / "python311._pth"
    if not pth.exists():
        raise FileNotFoundError(f"нет {pth}")
    pth.write_text(
        "python311.zip\n"
        ".\n"
        "..\\libs\n"
        "..\\app\n"
        "import site\n",
        encoding="ascii",
    )


def _write_sitecustomize(libs: Path) -> None:
    """Добавляет каталоги DLL в путь загрузки Windows для pymupdf/lxml."""
    (libs / "sitecustomize.py").write_text(
        "import os\n"
        "_here = os.path.dirname(__file__)\n"
        "for _sub in ('pymupdf', 'lxml'):\n"
        "    _p = os.path.join(_here, *_sub.split('/'))\n"
        "    if os.path.isdir(_p):\n"
        "        try:\n"
        "            os.add_dll_directory(_p)\n"
        "        except (AttributeError, OSError):\n"
        "            pass\n",
        encoding="ascii",
    )


def _zip_dir(src: Path, dst: Path, top_name: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(src.rglob("*")):
            arc = Path(top_name) / path.relative_to(src)
            if path.is_dir():
                zf.writestr(arc.as_posix() + "/", b"")
            else:
                zf.write(path, arc.as_posix())


def _git_value(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def _release_metadata(args: argparse.Namespace) -> tuple[str, str]:
    commit = args.commit or _git_value("rev-parse", "HEAD") or "unknown"
    tag = args.tag or _git_value("describe", "--tags", "--exact-match") or _git_value(
        "describe", "--tags", "--always"
    ) or "dev"
    return tag, commit


def _source_readme(tag: str, commit: str, stamp: str) -> str:
    return f"""# Исходники Anonymizer

Это соответствующий исходный код для портативной сборки.

- Релиз: {tag}
- Коммит: {commit}
- Сборка: {stamp}
- Лицензия: AGPL-3.0-or-later, см. LICENSE.

Здесь лежат `anonymizer/`, `tests/`, `pyproject.toml` и
`portable/build_portable.py` — тот же код, из которого собран `app/`.
Для сборки нужны embeddable Python 3.11 и Windows-колёса; команда:

```bash
python portable/build_portable.py --wheel-dir <каталог-с-колёсами>
```

`app/` в корне архива — рабочая копия для запуска; `src/` — исходники.
"""


def _copy_source_tree(build_dir: Path, tag: str, commit: str, stamp: str) -> None:
    src_dir = build_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "build", "cache")
    shutil.copytree(ROOT / "anonymizer", src_dir / "anonymizer", ignore=ignore)
    shutil.copytree(ROOT / "tests", src_dir / "tests", ignore=ignore)
    shutil.copytree(ROOT / "portable", src_dir / "portable", ignore=ignore)
    for name in (
        "pyproject.toml",
        "custom_terms.example.txt",
        "README.md",
        "LICENSE",
        "NOTICE",
        "LICENSE_RU.md",
        "SOURCE_CODE.md",
        "PRIVACY.md",
        "TRADEMARKS.md",
        "CLIENT_TRANSFER.md",
        "THIRD_PARTY_NOTICES.md",
    ):
        source = ROOT / name
        if source.is_file():
            shutil.copyfile(source, src_dir / name)
    if (ROOT / "LICENSES").is_dir():
        shutil.copytree(ROOT / "LICENSES", src_dir / "LICENSES", dirs_exist_ok=True)
    (src_dir / "README_SOURCE.md").write_text(
        _source_readme(tag, commit, stamp), encoding="utf-8"
    )
    if (build_dir / "VERSION.txt").is_file():
        shutil.copyfile(build_dir / "VERSION.txt", src_dir / "VERSION.txt")


def build(args: argparse.Namespace) -> Path:
    roots = [Path(p) for p in args.wheel_dir] + [
        ROOT / ".tmp" / "pyembed",
        ROOT / ".tmp" / "winwheels",
        ROOT / ".tmp" / "winwheels2",
        ROOT / ".tmp" / "winwheels3",
        ROOT / "portable" / "cache",
        ROOT / "portable" / "cache" / "wheels",
        ROOT / "portable" / "cache" / "sdist",
    ]
    python_zip = Path(args.python_zip) if args.python_zip else _find_one([PYTHON_ZIP_NAME], roots)
    wheels = {
        "openpyxl": _find_one(["openpyxl-*.whl"], roots),
        "et_xmlfile": _find_one(["et_xmlfile-*.whl"], roots),
        "xlrd": _find_one(["xlrd-*.whl"], roots),
        "xlwt": _find_one(["xlwt-*.whl"], roots),
        "python_docx": _find_one(["python_docx-*.whl"], roots),
        "typing_extensions": _find_one(["typing_extensions-*.whl"], roots),
        "lxml": _find_one(["lxml-*win_amd64.whl"], roots),
        "pymupdf": _find_one(["PyMuPDF-1.24.*win_amd64.whl"], roots),
        "olefile": _find_one(["olefile-*.whl"], roots),
    }
    sdists = {
        "xlutils": _find_one(["xlutils-*.tar.gz"], roots),
    }

    stamp = time.strftime("%Y%m%d-%H%M%S")
    tag, commit = _release_metadata(args)
    build_dir = Path(args.build_root) / f"anonymizer-portable-{stamp}"
    if build_dir.exists():
        build_dir = Path(args.build_root) / f"anonymizer-portable-{stamp}-2"
    libs = build_dir / "libs"
    python_dir = build_dir / "python"
    app_dir = build_dir / "app"
    libs.mkdir(parents=True, exist_ok=True)
    python_dir.mkdir(parents=True, exist_ok=True)

    _extract_zip(python_zip, python_dir)
    _write_python_pth(python_dir)
    _write_sitecustomize(libs)

    for name, wheel in wheels.items():
        _extract_wheel(wheel, libs)
        print(f"  + {name}: {wheel.name}")

    sdist_tmp = build_dir / ".sdist"
    for name, sdist in sdists.items():
        _copy_package_from_sdist(sdist, name, libs, sdist_tmp / name)
        print(f"  + {name}: {sdist.name}")

    shutil.copytree(
        ROOT / "anonymizer",
        app_dir / "anonymizer",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (build_dir / "in").mkdir(exist_ok=True)
    (build_dir / "out").mkdir(exist_ok=True)
    (build_dir / "private").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "custom_terms.example.txt", build_dir / "private" / "custom_terms.txt")
    for legal_name in (
        "LICENSE",
        "NOTICE",
        "LICENSE_RU.md",
        "SOURCE_CODE.md",
        "PRIVACY.md",
        "TRADEMARKS.md",
        "CLIENT_TRANSFER.md",
        "THIRD_PARTY_NOTICES.md",
    ):
        source = ROOT / legal_name
        if source.is_file():
            shutil.copyfile(source, build_dir / legal_name)
    if (ROOT / "LICENSES").is_dir():
        shutil.copytree(ROOT / "LICENSES", build_dir / "LICENSES", dirs_exist_ok=True)
    (build_dir / "run.bat").write_bytes(RUN_BAT.replace("\n", "\r\n").encode("cp866"))
    (build_dir / "README_RU.txt").write_text(README, encoding="utf-8-sig")
    (build_dir / "VERSION.txt").write_text(
        f"anonymizer portable\nrelease: {tag}\ncommit: {commit}\n"
        f"Python {PYTHON_VERSION}\nbuilt: {stamp}\n",
        encoding="utf-8",
    )

    source_code = build_dir / "SOURCE_CODE.md"
    if source_code.is_file():
        source_code.write_text(
            source_code.read_text(encoding="utf-8")
            + "\n## Точная сборка\n\n"
            + f"- Релиз: `{tag}`\n"
            + f"- Коммит: `{commit}`\n"
            + "- Эти же значения записаны в `VERSION.txt`.\n",
            encoding="utf-8",
        )

    _copy_source_tree(build_dir, tag, commit, stamp)

    dist = Path(args.dist) / "anonymizer-portable-win64.zip"
    _zip_dir(build_dir, dist, "anonymizer-portable")
    print(f"Готово: {dist} ({dist.stat().st_size / 1024 / 1024:.1f} МБ)")
    print(f"Папка сборки: {build_dir}")
    return dist


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel-dir", action="append", default=[], help="каталог с колёсами, можно несколько")
    parser.add_argument("--python-zip", default=None, help="python-3.11.x-embed-amd64.zip")
    parser.add_argument("--build-root", default=str(DEFAULT_BUILD_ROOT))
    parser.add_argument("--dist", default=str(DEFAULT_DIST))
    parser.add_argument("--tag", default=None, help="тег релиза для VERSION.txt")
    parser.add_argument("--commit", default=None, help="хеш коммита для VERSION.txt")
    return 0 if build(parser.parse_args(argv)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
