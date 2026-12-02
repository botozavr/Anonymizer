"""Ядро обезличивания: детерминированные псевдонимы и замена в тексте."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field


REGION_ADJ_STEMS = (
    "владимирск", "московск", "ярославск", "кировск", "нижегородск",
    "ростовск", "свердловск", "рязанск", "калужск", "курск", "саратовск",
    "ивановск", "воронежск", "тульск", "тверск", "костромск", "смоленск",
    "брянск", "орловск", "липецк", "тамбовск", "пензенск", "ульяновск",
    "самарск", "оренбургск", "челябинск", "тюменск", "омск", "новосибирск",
    "кемеровск", "иркутск", "красноярск", "приморск", "хабаровск", "амурск",
    "сахалинск", "камчатск", "мурманск", "архангельск", "вологодск",
    "псковск", "новгородск", "ленинградск", "калининградск", "курганск",
    "астраханск", "волгоградск", "белгородск", "томск", "пермск",
)


def inn_checksum_valid(inn: str) -> bool:
    """Проверка контрольного числа ИНН (10 или 12 цифр)."""
    if not inn.isdigit() or len(inn) not in (10, 12):
        return False
    digits = [int(d) for d in inn]
    if len(inn) == 10:
        weights = [2, 4, 10, 3, 5, 9, 4, 6, 8]
        control = sum(d * w for d, w in zip(digits[:9], weights)) % 11 % 10
        return control == digits[9]
    w1 = [7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
    w2 = [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
    c1 = sum(d * w for d, w in zip(digits[:10], w1)) % 11 % 10
    c2 = sum(d * w for d, w in zip(digits[:11], w2)) % 11 % 10
    return c1 == digits[10] and c2 == digits[11]


def _inn_with_checksum(base9: list[int], length: int) -> str:
    """Собирает ИНН нужной длины с корректным контрольным числом."""
    if length == 10:
        weights = [2, 4, 10, 3, 5, 9, 4, 6, 8]
        control = sum(d * w for d, w in zip(base9, weights)) % 11 % 10
        return "".join(map(str, base9)) + str(control)
    w1 = [7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
    c1 = sum(d * w for d, w in zip(base9, w1)) % 11 % 10
    w2 = [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
    c2 = sum(d * w for d, w in zip(base9 + [c1], w2)) % 11 % 10
    return "".join(map(str, base9)) + str(c1) + str(c2)


@dataclass
class Anonymizer:
    """Детерминированно заменяет реальные значения на псевдонимы."""

    seed: str = "anonymizer"
    _by_real: dict[str, str] = field(default_factory=dict)
    _by_category: dict[str, dict[str, str]] = field(default_factory=dict)
    _counters: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    _used_fakes: set[str] = field(default_factory=set)
    _pattern: re.Pattern[str] | None = field(default=None, init=False)
    _pattern_map: dict[str, str] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self._by_category = defaultdict(dict)

    def _invalidate_pattern(self) -> None:
        self._pattern = None
        self._pattern_map = {}

    def _ensure_pattern(self) -> re.Pattern[str] | None:
        if self._pattern is not None:
            return self._pattern
        terms = [real for real in self._by_real if len(real) >= 4]
        if not terms:
            self._pattern = None
            return None
        terms.sort(key=len, reverse=True)
        self._pattern_map = {}
        for real in terms:
            self._pattern_map.setdefault(real.lower(), self._by_real[real])
        parts = [
            r"(?<![А-Яа-яЁёA-Za-z0-9])" + re.escape(t) + r"(?![А-Яа-яЁёA-Za-z0-9])"
            for t in terms
        ]
        self._pattern = re.compile("|".join(parts), re.IGNORECASE)
        return self._pattern


    def _replace_known(self, text: str) -> str:
        pattern = self._ensure_pattern()
        if pattern is not None:
            mapping = self._pattern_map
            text = pattern.sub(lambda m: mapping[m.group(0).lower()], text)
        # Короткие термины (ИП, АО и т. п.) — только точным совпадением.
        for real, fake in self._by_real.items():
            if len(real) < 4 and real in text:
                text = text.replace(real, fake)
        return text

    # ------------------------------------------------------------------ add
    def add(self, category: str, real: str) -> str:
        """Регистрирует реальное значение и возвращает его псевдоним."""
        category = category.strip().lower()
        real = str(real).strip()
        if not real:
            return real
        if real in self._by_real:
            return self._by_real[real]
        fake = self._make_fake(category, real)
        self._by_real[real] = fake
        self._by_category[category][real] = fake
        self._used_fakes.add(fake)
        if category == "org":
            for variant in self._org_variants(real):
                if variant not in self._by_real:
                    self._by_real[variant] = fake
        elif category == "city":
            for variant in self._city_variants(real):
                if variant not in self._by_real:
                    self._by_real[variant] = fake
        elif category == "region":
            for variant in self._region_variants(real):
                if variant not in self._by_real:
                    self._by_real[variant] = fake
        self._invalidate_pattern()
        return fake

    @staticmethod
    def _inflect_word(word: str) -> list[str]:
        if not word:
            return []
        if word.endswith("а"):
            stem = word[:-1]
            return [stem + e for e in ("а", "ы", "е", "у", "ой")]
        if word.endswith("я"):
            stem = word[:-1]
            return [stem + e for e in ("я", "и", "е", "ю", "ей")]
        if word.endswith("ь"):
            stem = word[:-1]
            return [stem + e for e in ("ь", "я", "е", "ю", "ью")]
        if word.endswith("й"):
            stem = word[:-1]
            return [stem + e for e in ("й", "я", "е", "ю", "ем")]
        if word.endswith("о"):
            stem = word[:-1]
            return [stem + e for e in ("о", "а", "е", "у", "ом")]
        return [word, word + "а", word + "е", word + "у", word + "ом"]

    @classmethod
    def _city_variants(cls, real: str) -> set[str]:
        name = real.strip()
        prefix = ""
        for p in ("г.", "г", "город", "п.", "пос.", "с.", "д."):
            if name.lower().startswith(p + " "):
                prefix, name = p + " ", name[len(p) + 1 :]
                break
        variants: set[str] = {name}
        parts = name.split()
        if parts:
            last_forms = cls._inflect_word(parts[-1])
            variants.update(" ".join(parts[:-1] + [f]) for f in last_forms)
        if "-" in name:
            first, rest = name.split("-", 1)
            if name.endswith("-На-Дону"):
                variants.update(f + "-На-Дону" for f in cls._inflect_word(first))
            last = name.split("-")[-1]
            if last:
                head = name[: -len(last)]
                variants.update(head + f for f in cls._inflect_word(last))
        return {prefix + v for v in variants if v}

    @staticmethod
    def _region_variants(real: str) -> set[str]:
        adjective = real.split()[0] if real.split() else real
        if not adjective.endswith(("ая", "ой", "ую")):
            return {real}
        stem = adjective[:-2]
        forms = {stem + e for e in ("ая", "ой", "ую")}
        forms |= {f + " область" for f in forms}
        forms |= {f + " обл." for f in forms}
        return forms

    @staticmethod
    def _org_variants(real: str) -> set[str]:
        """Варианты написания организации: кавычки, пробелы, юрформа."""
        variants: set[str] = set()
        m = re.match(
            r"^(ООО|АО|ПАО|ЗАО|ИП|ГУП|МУП|ФГУП|ТД|ТПК|НПО)\s*[«\"“]?(.+?)[»\"”]?$",
            real,
            flags=re.IGNORECASE,
        )
        if not m:
            return variants
        prefix = m.group(1)
        name = m.group(2).strip().strip("«»\"“”").strip()
        if not name:
            return variants
        for q1, q2 in (("«", "»"), ('"', '"'), ("“", "”"), ("", "")):
            variants.add(f"{prefix} {q1}{name}{q2}".strip())
        if len(name) >= 6:
            variants.add(name)
        return variants


    def get(self, real: str) -> str | None:
        return self._by_real.get(str(real).strip())

    def _next_index(self, category: str) -> int:
        self._counters[category] += 1
        return self._counters[category]

    def _make_fake(self, category: str, real: str) -> str:
        n = self._next_index(category)
        if category == "org":
            return f"Организация {n:03d}"
        if category == "person":
            return f"Сотрудник {n:03d}"
        if category == "city":
            return f"Город {n:03d}"
        if category == "region":
            return f"Регион {n:03d}"
        if category == "address":
            return f"Адрес {n:03d}"
        if category == "object":
            return f"Объект {n:03d}"
        if category == "email":
            return f"org{n:03d}@example.invalid"
        if category == "url":
            return f"https://org{n:03d}.example.invalid"
        if category == "phone":
            return f"+7 000 000-00-{n:02d}"
        if category == "kpp":
            return f"7700000{n % 100:02d}"
        if category == "ogrn":
            return f"100000000000{n % 10}"
        if category == "inn":
            length = 12 if len(real) == 12 else 10
            # Детерминированная база: не совпадает с реальными значениями.
            digest = int(hashlib.sha256(f"{self.seed}:{real}".encode()).hexdigest(), 16)
            for attempt in range(10000):
                base = (digest + attempt) % (10 ** 9)
                base9 = [int(d) for d in f"{base:09d}"]
                fake = _inn_with_checksum(base9, length)
                if fake not in self._used_fakes and fake != real:
                    return fake
            raise RuntimeError("не удалось сгенерировать уникальный ИНН")
        # Неизвестная категория — нейтральный псевдоним.
        return f"Значение {n:03d}"

    # -------------------------------------------------------------- replace
    def anonymize_text(self, text: str) -> str:
        """Заменяет известные значения, коды ТЦ_, почты, ссылки и телефоны."""
        if not isinstance(text, str) or not text:
            return text

        # 1. Коды ТЦ_ с ИНН внутри: заменяем ИНН на псевдоним.
        def tc_repl(match: re.Match[str]) -> str:
            inn = match.group(2)
            fake = self.add("inn", inn)
            return f"{match.group(1)}{fake}{match.group(3)}"

        text = re.sub(
            r"(ТЦ_[^_\s]+_\d{2}_)(\d{10,12})(_)",
            tc_repl,
            text,
        )

        # 2. Точные известные значения, длинные раньше коротких.
        text = self._replace_known(text)

        # 2b. Области: «Примерскская область» и падежи -> «Регион N».
        def region_repl(match: re.Match[str]) -> str:
            adjective = match.group(1)
            base = re.sub(r"(ая|ой|ую)$", "ая", adjective, flags=re.IGNORECASE) + " область"
            return self.add("region", base)

        text = re.sub(
            r"\b([А-ЯЁ][а-яё]+ск(?:ая|ой|ую))\s+област(?:ь|и|ью)\b",
            region_repl,
            text,
            flags=re.IGNORECASE,
        )

        # Прилагательные региона без слова «область»: «Тестовской», «Тульскую».
        def region_adj_repl(match: re.Match[str]) -> str:
            word = match.group(1)
            if not word.lower().startswith(REGION_ADJ_STEMS):
                return word
            base = re.sub(r"(ая|ой|ую)$", "ая", word, flags=re.IGNORECASE) + " область"
            return self.add("region", base)

        text = re.sub(
            r"\b([А-ЯЁ][а-яё]+ск(?:ая|ой|ую))\b",
            region_adj_repl,
            text,
            flags=re.IGNORECASE,
        )

        # 2a. Реквизиты с явной подписью: ИНН, КПП, ОГРН.
        def labelled_repl(match: re.Match[str]) -> str:
            label = match.group(1).upper()
            sep = match.group(2)
            value = match.group(3)
            category = {"ИНН": "inn", "КПП": "kpp", "ОГРН": "ogrn"}.get(label)
            if category is None:
                return match.group(0)
            return f"{label}{sep}{self.add(category, value)}"

        text = re.sub(
            r"(?i)(ИНН|КПП|ОГРН)(\s*[:№]?\s*)(\d{9,15})",
            labelled_repl,
            text,
        )

        # 3. Почты, ссылки, телефоны — только если ещё не псевдонимы.
        def email_repl(match: re.Match[str]) -> str:
            value = match.group(0)
            if value.lower().endswith("example.invalid"):
                return value
            return self.add("email", value)

        text = re.sub(
            r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
            email_repl,
            text,
        )

        def url_repl(match: re.Match[str]) -> str:
            value = match.group(0)
            if "example.invalid" in value:
                return value
            return self.add("url", value)

        text = re.sub(r"https?://[^\s,;)\"']+", url_repl, text)

        def phone_repl(match: re.Match[str]) -> str:
            value = match.group(0)
            if value.startswith("+7 000"):
                return value
            return self.add("phone", value)

        text = re.sub(
            r"\+7[\s\-()]*\d{3,4}[\s\-()]*\d{2,3}(?:[\s\-]*\d{2}){2}",
            phone_repl,
            text,
        )
        return text

    # -------------------------------------------------------------- export
    def known_terms(self) -> list[tuple[str, str, str]]:
        """Все известные пары (категория, реальное, псевдоним), включая варианты."""
        return [("", real, fake) for real, fake in self._by_real.items()]

    def mapping_rows(self) -> list[tuple[str, str, str]]:
        """Пары (категория, реальное, псевдоним) для отчёта."""
        rows: list[tuple[str, str, str]] = []
        for category, items in self._by_category.items():
            for real, fake in items.items():
                rows.append((category, real, fake))
        return rows
