"""Пользовательский список значений, которые нужно заменить дополнительно."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from anonymizer.core import Anonymizer

CATEGORY_ALIASES = {
    "org": {"org", "организация", "организации", "фирма", "компания", "поставщик", "производитель"},
    "person": {"person", "фио", "сотрудник", "фамилия", "имя", "физлицо"},
    "city": {"city", "город", "населенныйпункт", "наспункт"},
    "region": {"region", "регион", "область"},
    "address": {"address", "адрес"},
    "object": {"object", "объект", "стройка"},
    "inn": {"inn", "инн"},
    "kpp": {"kpp", "кпп"},
    "ogrn": {"ogrn", "огрн"},
    "email": {"email", "e-mail", "почта", "мейл"},
    "url": {"url", "сайт", "ссылка", "гиперссылка"},
    "phone": {"phone", "телефон", "тел"},
}

ALIAS_TO_CATEGORY = {
    alias: category
    for category, aliases in CATEGORY_ALIASES.items()
    for alias in aliases
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
URL_RE = re.compile(r"https?://\S+$")
PHONE_RE = re.compile(r"\+?[78][\s\-()]*\d{3,4}[\s\-()]*\d{2,3}(?:[\s\-]*\d{2}){2}$")
LEGAL_RE = re.compile(r"\b(ООО|АО|ПАО|ЗАО|ИП|ГУП|МУП|ФГУП|ТД|ТПК|НПО)\b", re.IGNORECASE)
FIO_RE = re.compile(
    r"\b[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ][а-яё]{2,}(?:ович|евич|ьевич|овна|евна|ична|инична)\b"
)
INITIALS_RE = re.compile(
    r"\b[А-ЯЁ][а-яё]{2,}\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.|\b[А-ЯЁ]\.\s?[А-ЯЁ]\.\s+[А-ЯЁ][а-яё]{2,}"
)
SURNAME_RE = re.compile(r"^[А-ЯЁ][а-яё]+(?:ов|ев|ёв|ин|ын|ский|цкий|ова|ева|ёва|ина|ына|ская|цкая)$")
ORG_SUFFIX_RE = re.compile(
    r"\b(групп|строй|сервис|торг|компани|плюс|холдинг|завод|комбинат|предприятие|дсу|дрсу|дрп)\b",
    re.IGNORECASE,
)
FAKE_RE = re.compile(
    r"^(Организация|Сотрудник|Город|Регион|Адрес|Объект)\s+\d{3}$"
    r"|^org\d{3}@example\.invalid$"
    r"|^https://org\d{3}\.example\.invalid$"
    r"|^\+7 000 000-00-\d{2}$"
)


@dataclass(frozen=True)
class CustomTerm:
    category: str
    value: str
    line: int


def _normalize_alias(value: str) -> str:
    return re.sub(r"[\s_\-]+", "", value.casefold().strip())


def detect_category(value: str) -> str:
    """Угадывает категорию для строки без явного префикса."""
    value = value.strip()
    if EMAIL_RE.fullmatch(value):
        return "email"
    if URL_RE.fullmatch(value):
        return "url"
    if PHONE_RE.fullmatch(value):
        return "phone"
    labelled = re.fullmatch(r"(?i)(ИНН|КПП|ОГРН)\s*[:№]?\s*(\d{9,15})", value)
    if labelled:
        return {"ИНН": "inn", "КПП": "kpp", "ОГРН": "ogrn"}[labelled.group(1).upper()]
    if value.isdigit():
        if len(value) in (10, 12):
            return "inn"
        if len(value) == 9:
            return "kpp"
        if len(value) in (13, 15):
            return "ogrn"
    lower = value.casefold()
    if re.match(r"^(г\.|город\s)", lower):
        return "city"
    if "област" in lower:
        return "region"
    if LEGAL_RE.search(value):
        return "org"
    if FIO_RE.search(value) or INITIALS_RE.search(value):
        return "person"
    words = value.split()
    if len(words) == 1 and SURNAME_RE.fullmatch(value):
        return "person"
    if ORG_SUFFIX_RE.search(value):
        return "org"
    return "org"


def parse_custom_terms(text: str) -> tuple[list[CustomTerm], list[str]]:
    """Разбирает строки вида «фио: Иванов Иван Иванович» или просто значения."""
    terms: list[CustomTerm] = []
    warnings: list[str] = []
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        category = None
        value = line
        match = re.match(r"^([A-Za-zА-Яа-яЁё _\-]{2,30})\s*[:=]\s*(.+)$", line)
        if match:
            alias = _normalize_alias(match.group(1))
            category = ALIAS_TO_CATEGORY.get(alias)
            if category:
                value = match.group(2).strip()
            # Если слева не известный тип, это может быть URL или значение
            # с двоеточием — оставляем строку целиком.
        value = value.strip()
        for left, right in (('"', '"'), ("'", "'"), ("«", "»"), ("“", "”")):
            if len(value) > 1 and value.startswith(left) and value.endswith(right):
                value = value[1:-1].strip()
                break
        if not value:
            continue
        if FAKE_RE.match(value):
            warnings.append(f"строка {line_number}: значение уже похоже на псевдоним, пропущено")
            continue
        if category is None:
            labelled = re.fullmatch(r"(?i)(ИНН|КПП|ОГРН)\s*[:№]?\s*(\d{9,15})", value)
            if labelled:
                category = {"ИНН": "inn", "КПП": "kpp", "ОГРН": "ogrn"}[
                    labelled.group(1).upper()
                ]
                value = labelled.group(2)
            else:
                category = detect_category(value)
        terms.append(CustomTerm(category=category, value=value, line=line_number))
    return terms, warnings


def load_custom_terms(path: Path | None, anon: Anonymizer) -> tuple[int, list[str]]:
    """Читает файл и добавляет значения в Anonymizer. Возвращает число и предупреждения."""
    if path is None:
        return 0, []
    path = Path(path)
    if not path.exists():
        return 0, [f"файл своих значений не найден: {path}"]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="cp1251")
    terms, warnings = parse_custom_terms(text)
    count = 0
    for term in terms:
        anon.add(term.category, term.value)
        count += 1
    return count, warnings
