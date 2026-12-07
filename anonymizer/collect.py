"""Сбор реальных значений из файлов проекта для построения словаря замен."""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

import openpyxl
import pymupdf
import xlrd
from lxml import etree

from anonymizer.core import Anonymizer

TC_INN_RE = re.compile(r"ТЦ_[^_\s]+_\d{2}_(\d{10,12})_")
LABEL_RE = re.compile(
    r"^\s*(ИНН|КПП|ОГРН|Поставщик|Производитель|Организация|Адрес|Телефон|E-?mail|Почта|Сайт|Гиперссылка)\b",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s,;)\"']+")
PHONE_RE = re.compile(r"\+7[\s\-()]*\d{3,4}[\s\-()]*\d{2,3}(?:[\s\-]*\d{2}){2}")
LEGAL_RE = re.compile(r"\b(ООО|АО|ПАО|ЗАО|ИП|ГУП|МУП|ФГУП|ТД|ТПК|НПО)\b", re.IGNORECASE)
PERSON_RE = re.compile(
    r"\b[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.|\b[А-ЯЁ]\.\s?[А-ЯЁ]\.\s+[А-ЯЁ][а-яё]{2,}"
)
FIO_RE = re.compile(
    r"\b[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ][а-яё]{2,}(?:ович|евич|ьевич|овна|евна|ична|инична)\b"
)
ADMIN_RE = re.compile(r"\b(Администраци[яию]\s+[^,;.\n]{3,90})", re.IGNORECASE)
CITY_RE = re.compile(
    r"\b(?:г\.|город|п\.|пос\.|с\.|д\.)\s*([А-ЯЁ][А-Яа-яЁё\-]+(?:[ \t]+[А-ЯЁ][А-Яа-яЁё\-]+){0,2})"
)
CITY_STOP = {
    "заказчик",
    "администрация",
    "подрядчик",
    "итого",
    "всего",
    "объект",
    "наименование",
    "при",
    "стоимость",
    "минстроя",
    "основание",
}
REGION_RE = re.compile(r"\b([А-ЯЁ][а-яё]+ск(?:ая|ой|ую))\s+област(?:ь|и|ью)\b", re.IGNORECASE)
QUOTED_ORG_RE = re.compile(
    r"[«\"“]([^»\"”]{3,80}(?:ДРСУ|ДСУ|ДРП|завод|комбинат|предприятие|ПТК|ТД|ТПК|НПО)[^»\"”]{0,30})[»\"”]",
    re.IGNORECASE,
)
PERSON_LABEL_RE = re.compile(
    r"^\s*(Составил|Проверил|Разработал|ГИП|Подписант|ФИО)\b", re.IGNORECASE
)
OBJECT_LABEL_RE = re.compile(r"^\s*Наименование (стройки|объекта)", re.IGNORECASE)


def _add_person_if_valid(anon: Anonymizer, value: str) -> None:
    """Добавляет персону только если строка похожа на ФИО, а не на должность."""
    value = (value or "").strip()
    if not (5 <= len(value) <= 60):
        return
    bad = ("администрац", "город", "област", "район", "сметн", "составил", "проверил")
    if any(word in value.lower() for word in bad):
        return
    words = value.split()
    looks_like_full_name = len(words) >= 3 and all(w[:1].isupper() for w in words)
    if not looks_like_full_name and not re.search(r"[А-ЯЁ]\.\s?[А-ЯЁ]?\.?", value):
        return
    anon.add("person", value)


CATEGORY_BY_LABEL = {
    "ИНН": "inn",
    "КПП": "kpp",
    "ОГРН": "ogrn",
    "ПОСТАВЩИК": "org",
    "ПРОИЗВОДИТЕЛЬ": "org",
    "ОРГАНИЗАЦИЯ": "org",
    "АДРЕС": "address",
    "ТЕЛЕФОН": "phone",
    "EMAIL": "email",
    "ПОЧТА": "email",
    "САЙТ": "url",
    "ГИПЕРССЫЛКА": "url",
}


def _add_label(category: str, value) -> None:
    pass  # заменяется замыканием внутри collect_terms


def collect_free_text(text: str, anon: Anonymizer) -> None:
    """Извлекает коды, реквизиты, организации, персоны и города из свободного текста."""
    for m in TC_INN_RE.finditer(text):
        anon.add("inn", m.group(1))
    for label, value in re.findall(r"(?i)\b(ИНН|КПП|ОГРН)\b\s*[:№]?\s*(\d{9,15})", text):
        category = {"ИНН": "inn", "КПП": "kpp", "ОГРН": "ogrn"}[label.upper()]
        anon.add(category, value)
    for m in re.finditer(
        r"(?i)(?:ИНН\s*/\s*КПП|КПП\s*/\s*ИНН)\s*:?\s*(\d{9,12})(?:\s*/\s*(\d{9,12}))?",
        text,
    ):
        for value in m.groups():
            if value:
                anon.add("kpp" if len(value) == 9 else "inn", value)
    for m in EMAIL_RE.finditer(text):
        if not m.group(0).lower().endswith("example.invalid"):
            anon.add("email", m.group(0))
    for m in URL_RE.finditer(text):
        if "example.invalid" not in m.group(0):
            anon.add("url", m.group(0))
    for m in PHONE_RE.finditer(text):
        anon.add("phone", m.group(0))
    for m in LEGAL_RE.finditer(text):
        tail = text[m.start() : m.start() + 90]
        tail = re.split(
            r"[,;:\n(]|(?=\bИНН\b)|(?=\bКПП\b)|(?=\bАдрес\b)|(?=\d{2}\.\d{2}\.\d{4})",
            tail,
        )[0]
        tail = re.sub(r"\s*\.pdf$", "", tail, flags=re.IGNORECASE).strip()
        tail = tail.rstrip(")").strip()
        if len(tail) > len(m.group(0)) + 1 and not re.search(r"ИНН|КПП|http|@", tail, re.I):
            anon.add("org", tail)
    for m in CITY_RE.finditer(text):
        city = m.group(1).strip()
        if city.split()[0].casefold() in CITY_STOP:
            continue
        if len(city) >= 3 and not city.endswith(("-", ".")):
            anon.add("city", city)
            anon.add("city", f"г. {city}")
            anon.add("city", f"г.{city}")
    for m in REGION_RE.finditer(text):
        adjective = m.group(1)
        base = re.sub(r"(ая|ой|ую)$", "ая", adjective, flags=re.IGNORECASE) + " область"
        anon.add("region", base)
    for m in QUOTED_ORG_RE.finditer(text):
        anon.add("org", m.group(1).strip())
    for m in PERSON_RE.finditer(text):
        _add_person_if_valid(anon, m.group(0))
    for m in FIO_RE.finditer(text):
        _add_person_if_valid(anon, m.group(0))
    for m in ADMIN_RE.finditer(text):
        anon.add("org", m.group(1).strip())


def _collect_xlsx(path: Path, anon: Anonymizer) -> None:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            for row in rows:
                for idx, value in enumerate(row):
                    if not isinstance(value, str) or not value.strip():
                        continue
                    collect_free_text(value, anon)
                    person_match = PERSON_LABEL_RE.match(value)
                    if person_match:
                        for next_value in row[idx + 1 : idx + 4]:
                            if next_value not in (None, ""):
                                _add_person_if_valid(anon, str(next_value))
                                break
                    if OBJECT_LABEL_RE.match(value):
                        for next_value in row[idx + 1 : idx + 4]:
                            if next_value not in (None, ""):
                                object_value = str(next_value).strip()
                                if len(object_value) >= 20 and re.search(r"[А-Яа-яЁё]", object_value):
                                    anon.add("object", object_value)
                                break
                    m = LABEL_RE.match(value)
                    if not m:
                        continue
                    label = m.group(1).upper().replace("-", "")
                    category = CATEGORY_BY_LABEL.get(label)
                    if category is None:
                        continue
                    for next_value in row[idx + 1 : idx + 4]:
                        if next_value not in (None, ""):
                            anon.add(category, str(next_value).strip())
                            break
    finally:
        wb.close()


def _collect_xls(path: Path, anon: Anonymizer) -> None:
    book = xlrd.open_workbook(str(path))
    for sheet in book.sheets():
        for r in range(sheet.nrows):
            row = [sheet.cell_value(r, c) for c in range(sheet.ncols)]
            for idx, value in enumerate(row):
                if not isinstance(value, str) or not value.strip():
                    continue
                collect_free_text(value, anon)
                if PERSON_LABEL_RE.match(value):
                    for next_value in row[idx + 1 : idx + 4]:
                        if next_value not in (None, ""):
                            _add_person_if_valid(anon, str(next_value))
                            break
                if OBJECT_LABEL_RE.match(value):
                    for next_value in row[idx + 1 : idx + 4]:
                        if next_value not in (None, ""):
                            object_value = str(next_value).strip()
                            if len(object_value) >= 20 and re.search(r"[А-Яа-яЁё]", object_value):
                                anon.add("object", object_value)
                            break
                m = LABEL_RE.match(value)
                if not m:
                    continue
                label = m.group(1).upper().replace("-", "")
                category = CATEGORY_BY_LABEL.get(label)
                if category is None:
                    continue
                for next_value in row[idx + 1 : idx + 4]:
                    if next_value not in (None, ""):
                        anon.add(category, str(next_value).strip())
                        break


def _collect_gsfx(path: Path, anon: Anonymizer) -> None:
    with zipfile.ZipFile(path) as z:
        if "Data.xml" not in z.namelist():
            return
        root = etree.fromstring(z.read("Data.xml"))
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if el.tag == "Properties":
            for attr in ("Object", "Constr"):
                value = el.get(attr)
                if value:
                    anon.add("object", value)
                    collect_free_text(value, anon)
        if el.tag == "Counterparty":
            for attr, category in (
                ("Caption", "org"),
                ("INN", "inn"),
                ("KPP", "kpp"),
                ("Email", "email"),
                ("Url", "url"),
                ("Address", "address"),
                ("DefaultStorageAddress", "address"),
            ):
                value = el.get(attr)
                if value:
                    anon.add(category, value)
                    collect_free_text(value, anon)
        if el.tag == "Item" and el.get("Caption"):
            collect_free_text(el.get("Caption", ""), anon)
        for attr, value in el.attrib.items():
            if isinstance(value, str):
                collect_free_text(value, anon)
        if el.text:
            collect_free_text(el.text, anon)
    for sig in root.findall(".//GsDocSignatures/Item"):
        value = sig.get("Value")
        if value:
            _add_person_if_valid(anon, value)


def _collect_gge(path: Path, anon: Anonymizer) -> None:
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
    root = etree.parse(str(path), parser).getroot()
    # Объект — только корневое имя и имя объекта, но не имена ресурсов.
    root_name = root.findtext("Name")
    if root_name and len(root_name.strip()) > 20:
        anon.add("object", root_name.strip())
    obj_name = root.findtext("Object/Name")
    if obj_name and len(obj_name.strip()) > 20:
        anon.add("object", obj_name.strip())
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if el.text:
            collect_free_text(el.text, anon)
        for value in el.attrib.values():
            if isinstance(value, str):
                collect_free_text(value, anon)


def _collect_pdf(path: Path, anon: Anonymizer) -> None:
    doc = pymupdf.open(path)
    try:
        text = "".join(page.get_text() for page in doc)
    finally:
        doc.close()
    collect_free_text(text, anon)


def _collect_doc(path: Path, anon: Anonymizer) -> None:
    try:
        from anonymizer.handlers.doc import _extract_text

        text = _extract_text(path)
    except Exception:
        return
    collect_free_text(text, anon)


def collect_terms(src: Path, anon: Anonymizer) -> None:
    """Обходит источник и регистрирует все найденные сущности в Anonymizer."""
    src = Path(src)
    for dirpath, _dirnames, filenames in os.walk(src):
        for name in filenames:
            path = Path(dirpath) / name
            suffix = path.suffix.lower()
            try:
                if suffix in (".xlsx", ".xlsm"):
                    _collect_xlsx(path, anon)
                elif suffix == ".xls":
                    _collect_xls(path, anon)
                elif suffix == ".gsfx":
                    _collect_gsfx(path, anon)
                elif suffix == ".gge":
                    _collect_gge(path, anon)
                elif suffix == ".pdf":
                    _collect_pdf(path, anon)
                elif suffix == ".doc":
                    _collect_doc(path, anon)
                elif suffix == ".zip":
                    collect_terms_zip(path, anon)
                collect_free_text(Path(name).stem, anon)
            except Exception:
                # Один битый файл не должен срывать сбор.
                continue


def collect_terms_zip(path: Path, anon: Anonymizer) -> None:
    import tempfile

    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(prefix="collect_") as tmp:
        for info in z.infolist():
            if info.filename.endswith("/"):
                continue
            suffix = os.path.splitext(info.filename)[1].lower()
            if suffix not in (".gge", ".gsfx", ".pdf", ".xlsx", ".xlsm", ".doc"):
                collect_free_text(Path(info.filename).stem, anon)
                continue
            target = Path(tmp) / f"member_{len(os.listdir(tmp))}{suffix}"
            target.write_bytes(z.read(info.filename))
            if suffix in (".xlsx", ".xlsm"):
                _collect_xlsx(target, anon)
            elif suffix == ".gge":
                _collect_gge(target, anon)
            elif suffix == ".gsfx":
                _collect_gsfx(target, anon)
            elif suffix == ".pdf":
                _collect_pdf(target, anon)
            elif suffix == ".doc":
                _collect_doc(target, anon)
