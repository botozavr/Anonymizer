from pathlib import Path

from anonymizer.core import Anonymizer
from anonymizer.custom import detect_category, load_custom_terms, parse_custom_terms


def test_parse_explicit_and_autodetected_terms():
    text = """
    # комментарий
    фио: Иванов Иван Иванович
    организация = ООО «Пример-Строй»
    г. Примерск
    Тестовская область
    ИНН 0000000018
    user@example.org
    https://example.org
    +7 111 222-33-44
    """
    terms, warnings = parse_custom_terms(text)
    by_value = {term.value: term.category for term in terms}
    assert warnings == []
    assert by_value["Иванов Иван Иванович"] == "person"
    assert by_value["ООО «Пример-Строй»"] == "org"
    assert by_value["г. Примерск"] == "city"
    assert by_value["Тестовская область"] == "region"
    assert by_value["0000000018"] == "inn"
    assert by_value["user@example.org"] == "email"
    assert by_value["https://example.org"] == "url"
    assert by_value["+7 111 222-33-44"] == "phone"


def test_detect_category_for_bare_values():
    assert detect_category("ООО «Пример-Строй»") == "org"
    assert detect_category("Иванов Иван Иванович") == "person"
    assert detect_category("Иванов") == "person"
    assert detect_category("г. Примерск") == "city"
    assert detect_category("Тестовская область") == "region"
    assert detect_category("0000000018") == "inn"
    assert detect_category("111111111") == "kpp"
    assert detect_category("0000000000001") == "ogrn"


def test_load_custom_terms_adds_values_and_skips_pseudonyms(tmp_path: Path):
    path = tmp_path / "custom_terms.txt"
    path.write_text(
        "фио: Иванов Иван Иванович\n"
        "организация: ООО «Пример-Строй»\n"
        "Организация 001\n",
        encoding="utf-8",
    )
    a = Anonymizer(seed="test")
    count, warnings = load_custom_terms(path, a)
    assert count == 2
    assert any("похоже на псевдоним" in warning for warning in warnings)
    assert a.get("Иванов Иван Иванович") == "Сотрудник 001"
    assert a.get("ООО «Пример-Строй»") == "Организация 001"
