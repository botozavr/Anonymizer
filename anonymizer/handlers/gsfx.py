"""Обезличивание native-файлов «ГРАНД-Сметы» (.gsfx)."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from lxml import etree

from anonymizer.core import Anonymizer
from anonymizer.handlers.base import HandlerResult
from anonymizer.handlers.pdf import anonymize_pdf, placeholder_pdf_bytes


def _register_entities(root: etree._Element, anon: Anonymizer) -> None:
    field_categories = {
        "Caption": "org",
        "INN": "inn",
        "KPP": "kpp",
        "Email": "email",
        "Url": "url",
        "Address": "address",
        "DefaultStorageAddress": "address",
    }
    for cp in root.findall(".//Counterparty"):
        for attr, category in field_categories.items():
            value = cp.get(attr)
            if value:
                anon.add(category, value)
    for sig in root.findall(".//GsDocSignatures/Item"):
        value = sig.get("Value")
        if value:
            anon.add("person", value)


def _attachment_map(root: etree._Element, zip_names: list[str]) -> dict[str, str]:
    """Старое имя вложения -> нейтральное имя; учитывает Binary и файлы в zip."""
    mapping: dict[str, str] = {}
    counter = 0
    for binary in root.findall(".//Binary"):
        old = binary.get("Filename")
        if old and old not in mapping:
            counter += 1
            ext = os.path.splitext(old)[1] or ".bin"
            mapping[old] = f"attachment_{counter:03d}{ext}"
    for name in zip_names:
        if not name.startswith("Attachments/") or name.endswith("/"):
            continue
        base = os.path.basename(name)
        if base in mapping:
            continue
        counter += 1
        ext = os.path.splitext(base)[1] or ".bin"
        mapping[base] = f"attachment_{counter:03d}{ext}"
    return mapping


def _replace_attachment_refs(value: str, mapping: dict[str, str]) -> str:
    for old, new in mapping.items():
        variants = {
            old,
            quote(old),
            quote(old, safe=""),
            quote(old, safe="/()"),
            quote(old, safe="/()[]"),
            old.replace(" ", "%20"),
        }
        for variant in variants:
            if variant and variant in value:
                value = value.replace(variant, new)
    return value


def _anonymize_xml(root: etree._Element, anon: Anonymizer, att_map: dict[str, str]) -> int:
    replacements = 0
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr, value in list(el.attrib.items()):
            if not isinstance(value, str):
                continue
            new_value = _replace_attachment_refs(value, att_map)
            new_value = anon.anonymize_text(new_value)
            if new_value != value:
                el.set(attr, new_value)
                replacements += 1
        if el.text:
            new_text = _replace_attachment_refs(el.text, att_map)
            new_text = anon.anonymize_text(new_text)
            if new_text != el.text:
                el.text = new_text
                replacements += 1
        if el.tail:
            new_tail = _replace_attachment_refs(el.tail, att_map)
            new_tail = anon.anonymize_text(new_tail)
            if new_tail != el.tail:
                el.tail = new_tail
                replacements += 1

    # Явные поля вложений.
    for binary in root.findall(".//Binary"):
        old = binary.get("Filename")
        if old and old in att_map:
            new = att_map[old]
            binary.set("Filename", new)
            if binary.get("OriginalCaption") is not None:
                binary.set("OriginalCaption", new)
    for link in root.findall(".//Hyperlinks/Item"):
        caption = link.get("Caption")
        if caption and caption in att_map:
            link.set("Caption", att_map[caption])
    return replacements


def _process_attachments(
    zin: zipfile.ZipFile,
    att_map: dict[str, str],
    anon: Anonymizer,
    tmpdir: Path,
) -> tuple[dict[str, bytes], list[str]]:
    """Возвращает новые байты вложений и предупреждения."""
    new_bytes: dict[str, bytes] = {}
    warnings: list[str] = []
    for name in zin.namelist():
        if not name.startswith("Attachments/") or name.endswith("/"):
            continue
        base = os.path.basename(name)
        if base not in att_map:
            continue
        data = zin.read(name)
        if base.lower().endswith(".pdf"):
            tmp_src = tmpdir / f"src_{len(new_bytes):03d}.pdf"
            tmp_dst = tmpdir / f"dst_{len(new_bytes):03d}.pdf"
            tmp_src.write_bytes(data)
            result = anonymize_pdf(tmp_src, tmp_dst, anon, allow_scans=False)
            if result.status == "ok":
                new_bytes[base] = tmp_dst.read_bytes()
            else:
                warnings.append(f"scan_placeholder:{base}")
                new_bytes[base] = placeholder_pdf_bytes(
                    "Вложение удалено при обезличивании: скан без текстового слоя."
                )
        else:
            new_bytes[base] = data
    return new_bytes, warnings


def anonymize_gsfx(src: Path, dst: Path, anon: Anonymizer) -> HandlerResult:
    """Раскрывает .gsfx как zip, обезличивает Properties.txt, Data.xml и вложения."""
    src = Path(src)
    dst = Path(dst)
    warnings: list[str] = []
    replacements = 0
    with zipfile.ZipFile(src) as zin:
        names = zin.namelist()
        raw_data = zin.read("Data.xml")
        root = etree.fromstring(raw_data)
        _register_entities(root, anon)
        att_map = _attachment_map(root, names)
        with tempfile.TemporaryDirectory(prefix="gsfx_", dir=str(dst.parent)) as tmp:
            new_attachments, att_warnings = _process_attachments(zin, att_map, anon, Path(tmp))
            warnings.extend(att_warnings)
        # Обновляем Size у Binary по фактическим байтам.
        for binary in root.findall(".//Binary"):
            old = binary.get("Filename")
            if old in new_attachments:
                binary.set("Size", str(len(new_attachments[old])))

        replacements += _anonymize_xml(root, anon, att_map)
        new_data = etree.tostring(
            root,
            encoding="windows-1251",
            xml_declaration=True,
            pretty_print=False,
        )

        props_raw = zin.read("Properties.txt") if "Properties.txt" in names else b""
        props_text = props_raw.decode("cp1251", "replace")
        new_props = anon.anonymize_text(props_text)
        replacements += 1 if new_props != props_text else 0
        props_bytes = new_props.encode("cp1251", "replace")

        with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                name = info.filename
                data = zin.read(name)
                if name == "Data.xml":
                    data = new_data
                elif name == "Properties.txt":
                    data = props_bytes
                elif name.startswith("Attachments/") and not name.endswith("/"):
                    base = os.path.basename(name)
                    if base in att_map:
                        data = new_attachments.get(base, data)
                        name = os.path.join(os.path.dirname(name), att_map[base])
                new_info = zipfile.ZipInfo(name, date_time=info.date_time)
                new_info.compress_type = zipfile.ZIP_DEFLATED
                new_info.external_attr = info.external_attr
                new_info.internal_attr = info.internal_attr
                new_info.create_system = info.create_system
                zout.writestr(new_info, data)
    return HandlerResult(status="ok", replacements=replacements, warnings=warnings)
