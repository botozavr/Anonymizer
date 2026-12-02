"""Обезличивание PDF: текстовый слой и (при наличии) OCR для сканов."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pymupdf

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult

_BUNDLED_FONT = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"
DEJAVU = str(_BUNDLED_FONT if _BUNDLED_FONT.exists() else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
MIN_TEXT_CHARS = 5
_PUNCT_RE = re.compile(r"[«»\"“”'(),.;:№\-\u2010-\u2015]+")


def _norm(text: str) -> str:
    text = _PUNCT_RE.sub(" ", text.casefold())
    return re.sub(r"\s+", " ", text).strip()


def _union_rect(words: list[tuple]) -> pymupdf.Rect:
    x0 = min(w[0] for w in words)
    y0 = min(w[1] for w in words)
    x1 = max(w[2] for w in words)
    y1 = max(w[3] for w in words)
    return pymupdf.Rect(x0, y0, x1, y1)


def _page_has_large_image(page: pymupdf.Page) -> bool:
    area = page.rect.width * page.rect.height
    if area <= 0:
        return False
    for img in page.get_images(full=True):
        try:
            for rect in page.get_image_rects(img[0]):
                if abs(rect) > 0.45 * area:
                    return True
        except Exception:
            continue
    return False


def _short_text(text: str) -> str:
    for long, short in (
        ("Организация", "Орг."),
        ("Город", "Гор."),
        ("Регион", "Рег."),
        ("Сотрудник", "Сотр."),
        ("Адрес", "Адр."),
        ("Объект", "Об."),
    ):
        if text.startswith(long + " "):
            return short + text[len(long) :]
    return text


_FONT = pymupdf.Font(fontfile=DEJAVU)


def _insert_replacement(page: pymupdf.Page, rect: pymupdf.Rect, text: str, size: float) -> None:
    """Вставляет укороченный псевдоним, подбирая кегль под ширину места."""
    text = _short_text(text)
    if not text:
        return
    width_at_1 = _FONT.text_length(text, fontsize=1)
    fit = rect.width / width_at_1 if width_at_1 else size
    fontsize = max(4.0, min(size * 0.95, fit, rect.height * 0.9))
    baseline = rect.y1 - max(1.0, fontsize * 0.18)
    try:
        page.insert_text(
            (rect.x0, baseline),
            text,
            fontname="F0",
            fontfile=DEJAVU,
            fontsize=fontsize,
            color=(0, 0, 0),
        )
    except Exception:
        # Если шрифт не подошёл, не роняем весь файл: текст останется вырезанным.
        pass


def _small_image_rects(page: pymupdf.Page) -> list[pymupdf.Rect]:
    area = page.rect.width * page.rect.height
    if area <= 0:
        return []
    rects: list[pymupdf.Rect] = []
    for img in page.get_images(full=True):
        try:
            for rect in page.get_image_rects(img[0]):
                if 0 < abs(rect) < 0.3 * area:
                    rects.append(rect)
        except Exception:
            continue
    return rects


def _anonymize_text_page(page: pymupdf.Page, anon: Anonymizer, strip_images: bool = True) -> int:
    """Заменяет известные значения по словам (в т.ч. разбитые на spans) и regex-контакты."""
    words = page.get_text("words")
    if not words:
        return 0
    page_norm = " ".join(_norm(w[4]) for w in words)
    terms = [(real, fake) for _cat, real, fake in anon.known_terms() if len(real) >= 4]
    terms.sort(key=lambda item: len(_norm(item[0])), reverse=True)

    covered = [False] * len(words)
    replacements: list[tuple[pymupdf.Rect, str, float]] = []

    for real, fake in terms:
        term_norm = _norm(real)
        if not term_norm or term_norm not in page_norm:
            continue
        token_count = len(term_norm.split())
        for i in range(len(words)):
            if covered[i]:
                continue
            max_window = min(8, len(words) - i)
            for window in range(max(1, token_count - 1), min(max_window, token_count + 2) + 1):
                if any(covered[i : i + window]):
                    continue
                raw = " ".join(w[4] for w in words[i : i + window])
                if _norm(raw) == term_norm:
                    rect = _union_rect(words[i : i + window])
                    size = max(w[3] - w[1] for w in words[i : i + window])
                    replacements.append((rect, fake, size))
                    for j in range(i, i + window):
                        covered[j] = True
                    break

    # Реквизиты, разбитые на spans: ищем значения по тексту страницы.
    page_text = page.get_text()
    labelled: list[tuple[str, str]] = []
    for m in re.finditer(r"(?i)\b(ИНН|КПП|ОГРН)\b\s*[:№]?\s*(\d{9,15})", page_text):
        category = {"ИНН": "inn", "КПП": "kpp", "ОГРН": "ogrn"}[m.group(1).upper()]
        labelled.append((category, m.group(2)))
    for m in re.finditer(r"(?i)\bИНН\s*/\s*КПП\s*(\d{10,12})\s*/\s*(\d{9})", page_text):
        labelled.extend([("inn", m.group(1)), ("kpp", m.group(2))])
    for m in re.finditer(r"(?i)\bКПП\s*/\s*ИНН\s*(\d{9})\s*/\s*(\d{10,12})", page_text):
        labelled.extend([("kpp", m.group(1)), ("inn", m.group(2))])
    for m in re.finditer(
        r"(?i)(?:ИНН\s*/\s*КПП|КПП\s*/\s*ИНН)\s*:?\s*(\d{9,12})(?:\s*/\s*(\d{9,12}))?",
        page_text,
    ):
        for value in m.groups():
            if value:
                labelled.append(("kpp" if len(value) == 9 else "inn", value))
    for category, value in labelled:
        fake = anon.add(category, value)
        for rect in page.search_for(value):
            if any(rect.intersects(r) for r, _t, _s in replacements):
                continue
            replacements.append((rect, fake, rect.height))

    # Остатки: почты/ссылки/телефоны/коды ТЦ_ внутри отдельных spans.
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "")
                if not text.strip():
                    continue
                rect = pymupdf.Rect(span["bbox"])
                if any(rect.intersects(r) for r, _t, _s in replacements):
                    continue
                new_text = anon.anonymize_text(text)
                if new_text != text:
                    replacements.append((rect, new_text, float(span.get("size", 10))))

    if strip_images:
        for rect in _small_image_rects(page):
            replacements.append((rect, "", 0.0))

    if not replacements:
        return 0

    images = (
        pymupdf.PDF_REDACT_IMAGE_PIXELS
        if _page_has_large_image(page) or strip_images
        else pymupdf.PDF_REDACT_IMAGE_NONE
    )
    for rect, _new_text, _size in replacements:
        page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions(images=images)
    for rect, new_text, size in replacements:
        _insert_replacement(page, rect, new_text, size)
    return len(replacements)


def _scan_needs_ocr(page: pymupdf.Page) -> bool:
    return len(page.get_text().strip()) < MIN_TEXT_CHARS


def _ocr_page(page: pymupdf.Page, anon: Anonymizer) -> int:
    """OCR-путь: требует pytesseract и бинарник tesseract с русским языком."""
    if shutil.which("tesseract") is None:
        raise RuntimeError("tesseract не установлен")
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - зависит от окружения
        raise RuntimeError("нет pytesseract/Pillow") from exc

    # TODO: полноценный OCR-путь будет добавлен после установки tesseract.
    raise RuntimeError("OCR-путь ещё не реализован")


def anonymize_pdf(
    src: Path,
    dst: Path,
    anon: Anonymizer,
    allow_scans: bool = False,
    strip_images: bool = True,
) -> HandlerResult:
    """Обезличивает текстовый слой; сканы требуют OCR или пропускаются."""
    src = Path(src)
    dst = Path(dst)
    doc = pymupdf.open(src)
    replacements = 0
    warnings: list[str] = []
    try:
        for page in doc:
            if _scan_needs_ocr(page):
                warnings.append("scan_without_text")
                if not allow_scans:
                    return HandlerResult(status="skipped_scan", replacements=replacements, warnings=warnings)
                try:
                    replacements += _ocr_page(page, anon)
                except RuntimeError as exc:
                    return HandlerResult(
                        status="skipped_scan",
                        replacements=replacements,
                        warnings=warnings + [str(exc)],
                    )
            else:
                replacements += _anonymize_text_page(page, anon, strip_images=strip_images)
        doc.save(dst, garbage=4, deflate=True)
    finally:
        doc.close()
    return HandlerResult(status="ok", replacements=replacements, warnings=warnings)


def placeholder_pdf_bytes(message: str) -> bytes:
    """Безопасная заглушка вместо скана, который не удалось обезличить."""
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(
            pymupdf.Rect(50, 50, 545, 200),
            message,
            fontname="F0",
            fontfile=DEJAVU,
            fontsize=12,
            color=(0.2, 0.2, 0.2),
        )
        return doc.tobytes()
    finally:
        doc.close()
