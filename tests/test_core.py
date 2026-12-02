import re

import pytest

from anonymizer.core import Anonymizer, inn_checksum_valid


def test_replaces_known_organization_name():
    a = Anonymizer(seed="test")
    fake = a.add("org", "ООО «Пример-Строй»")
    assert fake == "Организация 001"
    out = a.anonymize_text("Поставщик: ООО «Пример-Строй», ИНН 0000000018")
    assert "ООО «Пример-Строй»" not in out
    assert "0000000018" not in out
    assert "Поставщик: Организация 001" in out
    assert "ИНН " in out


def test_same_real_value_gets_same_fake():
    a = Anonymizer(seed="test")
    assert a.add("org", "ООО «Пример-Строй»") == a.add("org", "ООО «Пример-Строй»")
    assert a.add("org", "ООО «Тест-Сервис»") == "Организация 002"


def test_tc_code_inn_is_replaced_and_code_shape_preserved():
    a = Anonymizer(seed="test")
    a.add("inn", "0000000018")
    out = a.anonymize_text("ТЦ_20.2.12.03_77_0000000018_21.02.2025_02_2.1")
    assert "0000000018" not in out
    assert out.startswith("ТЦ_20.2.12.03_77_")
    assert "_21.02.2025_02_2.1" in out


def test_fake_inn_has_valid_checksum():
    a = Anonymizer(seed="test")
    fake = a.add("inn", "0000000018")
    assert len(fake) == 10
    assert fake.isdigit()
    assert inn_checksum_valid(fake)


def test_replaces_email_url_and_phone():
    a = Anonymizer(seed="test")
    out = a.anonymize_text(
        "Почта: user@example.org, сайт https://example.org, тел. +7 (4922) 53-77-08"
    )
    assert "user@example.org" not in out
    assert "https://example.org" not in out
    assert "+7 (4922) 53-77-08" not in out
    assert "@example.invalid" in out
    assert ".example.invalid" in out
    assert "000-00-" in out


def test_longest_term_wins():
    a = Anonymizer(seed="test")
    a.add("org", "Пример-Строй")
    a.add("org", "ООО «Пример-Строй»")
    out = a.anonymize_text("ООО «Пример-Строй» и Пример-Строй")
    assert out.count("Организация") == 2
    assert "Пример-Строй" not in out


def test_replaces_labelled_inn_kpp_ogrn():
    a = Anonymizer(seed="test")
    out = a.anonymize_text("ИНН 0000000018, КПП 999999999, ОГРН 0000000000001")
    assert "0000000018" not in out
    assert "999999999" not in out
    assert "0000000000001" not in out
    assert re.search(r"ИНН \d{10}", out)
    assert re.search(r"КПП \d{9}", out)
    assert re.search(r"ОГРН \d{13}", out)


def test_org_quote_variants_are_replaced():
    a = Anonymizer(seed="test")
    a.add("org", "ООО «Пример-Строй»")
    out = a.anonymize_text('ООО "Пример-Строй" и ООО Пример-Строй')
    assert "Пример-Строй" not in out
    assert out.count("Организация 001") == 2


def test_city_variants_cover_cases_and_do_not_split_words():
    a = Anonymizer(seed="test")
    a.add("city", "Примерск")
    assert "Примерска" in a._by_real
    assert a.anonymize_text("во Примерске") == "во Город 001"
    assert a.anonymize_text("Сметная документация") == "Сметная документация"


def test_truncated_city_does_not_create_single_letter_aliases():
    a = Anonymizer(seed="test")
    a.add("city", "Полино-")
    assert "а" not in a._by_real
    assert a.anonymize_text("Сметная документация") == "Сметная документация"


def test_region_adjective_does_not_touch_street_names():
    a = Anonymizer(seed="test")
    assert a.anonymize_text("ул. Первомайская") == "ул. Первомайская"
    assert a.anonymize_text("ул. Демонстрационная") == "ул. Демонстрационная"


def test_region_adjective_still_replaced():
    a = Anonymizer(seed="test")
    out = a.anonymize_text("в Тестовской области")
    assert "Регион 001" in out
    assert "Тестовской" not in out
