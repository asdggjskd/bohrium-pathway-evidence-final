"""Non-rasterizing, target-specific edits of supplied editable SVG sources."""
from __future__ import annotations

import copy
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _etag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


_NON_TEXT_CONTENT = {"title", "desc", "metadata", "style", "script", "defs"}


def _is_svg_text(element: ET.Element) -> bool:
    if not isinstance(element.tag, str):
        return False
    namespace = element.tag[1:].split("}", 1)[0] if element.tag.startswith("{") else ""
    return namespace in {"", "http://www.w3.org/2000/svg"} and _etag(element) in {"text", "tspan"}


def _text_chunks(element: ET.Element):
    """Text content inside the selected editable text domain; exclude metadata and comments."""
    if element.text is not None:
        yield element, "text"
    for child in element:
        namespace = child.tag[1:].split("}", 1)[0] if isinstance(child.tag, str) and child.tag.startswith("{") else ""
        if not isinstance(child.tag, str) or namespace not in {"", "http://www.w3.org/2000/svg"} or _etag(child) in _NON_TEXT_CONTENT:
            if child.tail is not None:
                yield child, "tail"
            continue
        yield from _text_chunks(child)
        if child.tail is not None:
            yield child, "tail"


def _visible_text(element: ET.Element) -> str:
    return "".join(element.text if slot == "text" else element.tail for element, slot in _text_chunks(element))


def _nested_text_elements(element: ET.Element):
    for child in element:
        if _etag(child) in _NON_TEXT_CONTENT:
            continue
        if _is_svg_text(child):
            yield child
        else:
            yield from _nested_text_elements(child)


def _unique_text_target(target: ET.Element) -> tuple[ET.Element | None, int]:
    if _is_svg_text(target):
        return target, 1
    matches = list(_nested_text_elements(target))
    return (matches[0] if len(matches) == 1 else None), len(matches)


def apply_svg_edits(graph: dict[str, Any], output_svg: Path, case_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    base_value = graph.get("base_svg")
    checks: list[dict[str, Any]] = []
    manifest: dict[str, Any] = {"mode": "edit", "base_svg": base_value, "edits": [], "unchanged_element_ids": []}
    if not base_value:
        return [{"check": "source SVG supplied", "result": "fail", "detail": "mode=edit requires base_svg."}], manifest
    base = Path(str(base_value))
    if not base.is_absolute():
        base = case_path.parent / base
    if not base.is_file() or base.suffix.lower() != ".svg":
        return [{"check": "source SVG supplied", "result": "fail", "detail": f"Editable SVG not found: {base}"}], manifest
    try:
        for _, namespace in ET.iterparse(str(base), events=("start-ns",)):
            prefix, uri = namespace
            ET.register_namespace(prefix or "", uri)
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        tree = ET.parse(str(base), parser=parser)
    except (OSError, ET.ParseError) as exc:
        return [{"check": "source SVG parsed", "result": "fail", "detail": str(exc)}], manifest
    root = tree.getroot()
    if _etag(root) != "svg":
        return [{"check": "source SVG parsed", "result": "fail", "detail": "Root element is not SVG."}], manifest
    original = copy.deepcopy(root)
    original_by_id = {el.get("id"): el for el in original.iter() if el.get("id")}
    original_ids = set(original_by_id)
    manifest["original_element_ids"] = sorted(original_ids)
    edited_text_containers: list[ET.Element] = []
    for edit in graph.get("edits", []):
        target_id = str(edit.get("target_id", ""))
        matches = [el for el in root.iter() if el.get("id") == target_id]
        record = {"target_id": target_id, "operation": edit.get("operation"), "reason": edit.get("reason")}
        if not matches:
            record["result"] = "fail"
            record["detail"] = "Target ID does not exist."
            checks.append({"check": f"edit target {target_id}", "result": "fail", "detail": record["detail"]})
            manifest["edits"].append(record)
            continue
        if len(matches) != 1:
            record["result"] = "fail"
            record["detail"] = f"Target ID is not unique ({len(matches)} matches)."
            checks.append({"check": f"edit target {target_id}", "result": "fail", "detail": record["detail"]})
            manifest["edits"].append(record)
            continue
        target = matches[0]
        text_target = None
        operation = edit.get("operation")
        value = edit.get("value")
        record["before"] = _visible_text(target) if operation == "text" else target.get(str(edit.get("attribute")))
        if value is None and operation in {"text", "attribute"}:
            record["result"] = "fail"
            record["detail"] = "A null value does not replace text or attributes. Supply an explicit value; an empty string deliberately clears text."
        elif operation == "text":
            text_target, text_count = _unique_text_target(target)
            if text_target is None:
                record["result"] = "fail"
                record["detail"] = f"Target contains {text_count} editable SVG text elements. Select an existing text/tspan ID or a group containing exactly one text element."
            else:
                chunks = list(_text_chunks(text_target))
                anchor = next((element for element, slot in chunks if slot == "text" and (element.text or "").strip()), None)
                if anchor is None:
                    anchor = next((element for element, slot in chunks if element is not text_target and _is_svg_text(element)), text_target)
                for element, slot in chunks:
                    if slot == "text":
                        element.text = ""
                    else:
                        element.tail = ""
                anchor.text = str(value)
                if text_target.get("id"):
                    record["text_target_id"] = text_target.get("id")
                record["after"] = _visible_text(text_target)
                record["result"] = "pass" if record["after"] == str(value) else "fail"
                if record["result"] == "pass":
                    edited_text_containers.append(text_target)
                else:
                    record["detail"] = "Serialized visible text does not equal the requested replacement; review the source text structure."
        elif operation == "attribute":
            attribute = edit.get("attribute")
            if not attribute:
                record["result"] = "fail"
                record["detail"] = "Attribute edit has no attribute name."
            else:
                target.set(str(attribute), str(value))
                record["result"] = "pass"
        elif operation == "remove":
            parent = next((candidate for candidate in root.iter() if target in list(candidate)), None)
            if parent is None:
                record["result"] = "fail"
                record["detail"] = "Cannot remove the SVG root or find its parent."
            else:
                parent.remove(target)
                record["result"] = "pass"
        else:
            record["result"] = "fail"
            record["detail"] = f"Unsupported operation: {operation}"
        record["after"] = _visible_text(text_target if text_target is not None else target) if operation == "text" else value
        checks.append({"check": f"edit target {target_id}", "result": record["result"], "detail": record.get("detail", record["reason"])})
        manifest["edits"].append(record)
    targeted = {str(item.get("target_id")) for item in graph.get("edits", [])}
    # Ancestors of an edited element are expected to serialize with the same descendant change;
    # they are not unrelated modifications. Siblings and unrelated layers remain strictly checked.
    expected_containers = set(targeted)
    for element in root.iter():
        descendants = list(element.iter())
        if any(descendant.get("id") in targeted for descendant in descendants[1:]) and element.get("id"):
            expected_containers.add(element.get("id"))
    for text_target in edited_text_containers:
        expected_containers.update(element.get("id") for element in text_target.iter() if element.get("id"))
    unchanged = []
    changed_unexpectedly = []
    for element in root.iter():
        element_id = element.get("id")
        if not element_id or element_id in expected_containers:
            continue
        before = original_by_id.get(element_id)
        if before is not None and ET.tostring(before, encoding="utf-8") == ET.tostring(element, encoding="utf-8"):
            unchanged.append(element_id)
        elif before is not None:
            changed_unexpectedly.append(element_id)
    manifest["unchanged_element_ids"] = sorted(unchanged)
    manifest["unexpectedly_changed_ids"] = sorted(changed_unexpectedly)
    manifest["removed_ids"] = sorted(original_ids - {el.get("id") for el in root.iter() if el.get("id")})
    checks.append({
        "check": "unrelated SVG elements preserved",
        "result": "pass" if not changed_unexpectedly else "fail",
        "detail": f"{len(unchanged)} non-target elements byte-equivalent after XML serialization at the element level; unexpected={changed_unexpectedly}",
    })
    try:
        output_svg.parent.mkdir(parents=True, exist_ok=True)
        tree.write(str(output_svg), encoding="utf-8", xml_declaration=True, short_empty_elements=True)
        digest = hashlib.sha256(output_svg.read_bytes()).hexdigest()
        manifest["edited_svg_sha256"] = digest
        checks.append({"check": "edited SVG written", "result": "pass", "detail": f"{output_svg.name} sha256={digest}"})
        successful_edits = [record for record in manifest["edits"] if record.get("result") == "pass"]
        if successful_edits:
            change_log = graph.setdefault("change_log", [])
            if not isinstance(change_log, list):
                checks.append({"check": "edit change log writable", "result": "fail", "detail": "graph.change_log must be a list; source metadata was not overwritten."})
            else:
                for record in successful_edits:
                    entry = {key: record.get(key) for key in ("target_id", "operation", "before", "after", "reason")}
                    entry["file"] = output_svg.name
                    if record.get("text_target_id"):
                        entry["text_target_id"] = record["text_target_id"]
                    change_log.append(entry)
    except OSError as exc:
        checks.append({"check": "edited SVG written", "result": "fail", "detail": str(exc)})
    return checks, manifest
