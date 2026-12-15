"""Independent structural, layout, encoding, and artifact checks."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


EDGE_KINDS = {"activate", "inhibit", "bind", "modify", "transport"}
ENTITY_KINDS = {"gene", "protein", "complex", "cell", "compartment"}


def check(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"check": name, "result": "pass" if passed else "fail", "detail": detail}


def verify_graph(graph: dict[str, Any]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    entities = graph.get("entities") if isinstance(graph.get("entities"), list) else []
    edges = graph.get("edges") if isinstance(graph.get("edges"), list) else []
    zones = graph.get("zones") if isinstance(graph.get("zones"), list) else []
    checks.append(check("entities present", bool(entities), f"{len(entities)} entities."))
    checks.append(check("relations present", bool(edges), f"{len(edges)} relations; no mechanism edges were invented."))
    ids = [str(item.get("id", "")) for item in entities]
    checks.append(check("entity IDs unique and nonempty", all(ids) and len(ids) == len(set(ids)), f"{len(set(ids))} unique IDs for {len(ids)} entities."))
    entity_map = {str(item.get("id")): item for item in entities}
    checks.append(check("entity display names nonempty", all(isinstance(item.get("name"), str) and item.get("name").strip() for item in entities), "Source spelling must remain present in every entity.name."))
    checks.append(check("entity kinds legal", all(item.get("kind") in ENTITY_KINDS for item in entities), f"Allowed={sorted(ENTITY_KINDS)}"))
    zone_ids = [str(zone.get("id", "")) for zone in zones]
    checks.append(check("zone IDs unique and nonempty", bool(zones) and all(zone_ids) and len(zone_ids) == len(set(zone_ids)), f"Zones={zone_ids}"))
    compartment_bad = [item.get("id") for item in entities if str(item.get("compartment")) not in zone_ids and item.get("kind") != "compartment"]
    checks.append(check("entity compartments resolve", not compartment_bad, f"Unresolved={compartment_bad}"))
    edge_ids = [str(edge.get("id") or f"edge-{index}") for index, edge in enumerate(edges, start=1)]
    checks.append(check("edge IDs unique", len(edge_ids) == len(set(edge_ids)), f"{len(edge_ids)} edges."))
    invalid_kinds = [edge.get("id") for edge in edges if edge.get("kind") not in EDGE_KINDS]
    checks.append(check("five-class interaction vocabulary", not invalid_kinds, f"Allowed={sorted(EDGE_KINDS)}; invalid={invalid_kinds}"))
    missing_endpoints = [edge.get("id") for edge in edges if str(edge.get("src")) not in entity_map or str(edge.get("dst")) not in entity_map]
    checks.append(check("edge endpoints exist", not missing_endpoints, f"Invalid edges={missing_endpoints}"))
    loops = [edge.get("id") for edge in edges if edge.get("src") == edge.get("dst")]
    checks.append(check("self-loop semantics explicit", not loops or all(edge.get("label") for edge in edges if edge.get("src") == edge.get("dst")), f"Self loops={loops}; these require explicit modification labels."))
    encoding = graph.get("legend_encoding") if isinstance(graph.get("legend_encoding"), dict) else {}
    channels = encoding.get("channels") if isinstance(encoding.get("channels"), list) else []
    required_channels = {"node.shape_and_font", "edge.stroke_dash_and_terminal"}
    present_channels = {str(item.get("visual_channel")) for item in channels if isinstance(item, dict)}
    checks.append(check("visual channels mapped to data fields", required_channels <= present_channels and all(item.get("data_field") and "encoding" in item for item in channels if isinstance(item, dict)), f"Channels={sorted(present_channels)}"))
    shape_map = encoding.get("entity_shapes", {})
    used_entity_kinds = {item.get("kind") for item in entities}
    shapes = [shape_map.get(kind, {}).get("shape") for kind in used_entity_kinds]
    checks.append(check("entity shape encodings available", all(shape in {"parallelogram", "rounded_rectangle", "hexagon", "ellipse", "rectangle"} for shape in shapes), f"Kinds/shapes={dict(zip(used_entity_kinds, shapes))}"))
    style_map = encoding.get("edge_styles", {})
    used_edges = {edge.get("kind") for edge in edges}
    checks.append(check("edge style encodings available", all(kind in style_map for kind in used_edges), f"Used kinds={sorted(used_edges)}"))
    gene_faces = [shape_map.get("gene", {}).get("font_style"), "italic"]
    protein_faces = [shape_map.get("protein", {}).get("font_style"), "normal"]
    checks.append(check("gene/protein typography distinguished", gene_faces[0] == gene_faces[1] and protein_faces[0] == protein_faces[1], "Gene labels italic; protein labels upright; original spelling retained."))
    duplicate_names: dict[str, set[str]] = {}
    for item in entities:
        duplicate_names.setdefault(str(item.get("name")), set()).add(str(item.get("kind")))
    ambiguous = {name: sorted(kinds) for name, kinds in duplicate_names.items() if len(kinds) > 1}
    disclosed = bool(graph.get("uncertainty"))
    checks.append(check("same-name entity kinds disambiguated", not ambiguous or disclosed, f"Same-label distinct kinds={ambiguous}; explicit IDs retained; uncertainty records present={disclosed}."))
    def numeric_tokens(item: dict[str, Any]) -> set[float]:
        values: set[float] = set()
        for evidence in item.get("evidence", []) if isinstance(item.get("evidence"), list) else []:
            if not isinstance(evidence, dict):
                continue
            for token in re.findall(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", str(evidence.get("quote", ""))):
                try:
                    values.add(float(token))
                except ValueError:
                    pass
        return values
    for collection, fields in ((entities, ("expression", "evidence_strength", "size_value")), (edges, ("evidence_strength",))):
        for item in collection:
            for field in fields:
                raw_value = item.get(field)
                if raw_value in (None, ""):
                    continue
                try:
                    numeric_value = float(raw_value)
                except (TypeError, ValueError):
                    continue
                checks.append(check(
                    f"numeric provenance {item.get('id', item.get('src'))}.{field}",
                    numeric_value in numeric_tokens(item),
                    f"Value={numeric_value}; source-quote numbers={sorted(numeric_tokens(item))}; quantitative mappings cannot invent or transform values without an explicit derived-data record.",
                ))
    return checks


def verify_layout(graph: dict[str, Any]) -> list[dict[str, Any]]:
    entities = graph.get("entities", [])
    checks: list[dict[str, Any]] = []
    boxes = []
    for entity in entities:
        try:
            x, y = float(entity["x"]), float(entity["y"])
            w, h = float(entity["width"]), float(entity["height"])
            boxes.append((entity["id"], x - w / 2, y - h / 2, x + w / 2, y + h / 2))
        except (KeyError, TypeError, ValueError):
            checks.append(check(f"layout {entity.get('id')}", False, "Missing or nonnumeric bounding box."))
    overlaps = []
    for index, a in enumerate(boxes):
        for b in boxes[index + 1:]:
            ix = min(a[3], b[3]) - max(a[1], b[1])
            iy = min(a[4], b[4]) - max(a[2], b[2])
            if ix > 1 and iy > 1:
                overlaps.append([a[0], b[0], round(ix * iy, 2)])
    checks.append(check("node bounding boxes do not overlap", not overlaps, f"Overlaps={overlaps}"))
    membrane = next((zone for zone in graph.get("zones", []) if zone.get("role") == "membrane" or zone.get("id") == "membrane"), None)
    bad_transmembrane = []
    if membrane:
        top, bottom = float(membrane.get("_y", 0)), float(membrane.get("_y", 0)) + float(membrane.get("_height", 0))
        for entity in entities:
            if entity.get("transmembrane"):
                y, h = float(entity.get("y", 0)), float(entity.get("height", 0))
                if entity.get("compartment") != membrane.get("id") or not (y - h / 2 < top and y + h / 2 > bottom):
                    bad_transmembrane.append(entity.get("id"))
        checks.append(check("transmembrane elements intersect membrane band", not bad_transmembrane, f"Invalid={bad_transmembrane}; membrane y=[{top}, {bottom}]."))
    else:
        trans = [item.get("id") for item in entities if item.get("transmembrane")]
        checks.append(check("membrane zone present for transmembrane elements", not trans, f"Transmembrane entities={trans}; no membrane zone."))
    outside_zone = []
    zone_map = {str(zone.get("id")): zone for zone in graph.get("zones", [])}
    for entity in entities:
        if entity.get("transmembrane") or entity.get("kind") == "compartment":
            continue
        zone = zone_map.get(str(entity.get("compartment")))
        if not zone:
            continue
        top = float(zone.get("_y", 0))
        bottom = top + float(zone.get("_height", 0))
        y, h = float(entity.get("y", 0)), float(entity.get("height", 0))
        if y - h / 2 < top - 1 or y + h / 2 > bottom + 1:
            outside_zone.append({"entity": entity.get("id"), "compartment": entity.get("compartment"), "node_y": [y - h / 2, y + h / 2], "zone_y": [top, bottom]})
    checks.append(check("entities remain inside declared compartments", not outside_zone, f"Outside={outside_zone}"))
    crowded = []
    for zone in graph.get("zones", []):
        members = [item for item in entities if item.get("compartment") == zone.get("id")]
        if len(members) > 6 and not all("_layout_row" in item or ("x" in item and "y" in item) for item in members):
            crowded.append({"zone": zone.get("id"), "count": len(members)})
    checks.append(check("automatic layout density", not crowded, f"Dense zones use reviewed coordinates or assigned adaptive rows: {crowded}."))
    by_id = {str(item.get("id")): item for item in entities}
    inversions = []
    for index, edge in enumerate(graph.get("edges", []), start=1):
        source = by_id.get(str(edge.get("src")))
        target = by_id.get(str(edge.get("dst")))
        if not source or not target or edge.get("feedback"):
            continue
        if source.get("compartment") == target.get("compartment") and source.get("_layout_row") == target.get("_layout_row") and float(source.get("x", 0)) > float(target.get("x", 0)) + 1:
            inversions.append(str(edge.get("id") or f"edge-{index}"))
    flow_check = check("same-row forward flow ordering", not inversions, f"Backward non-feedback same-row edges={inversions}; explicit feedback is routed separately.")
    if inversions:
        flow_check["result"] = "warn"
        flow_check["detail"] += " Cyclic or binding notation requires Agent visual review rather than automatic reversal."
    checks.append(flow_check)
    return checks


def verify_svg(svg: Path, graph: dict[str, Any]) -> list[dict[str, Any]]:
    if not svg.is_file() or svg.stat().st_size < 300:
        return [check("editable SVG exists", False, "SVG missing or too small.")]
    try:
        root = ET.parse(str(svg)).getroot()
    except (OSError, ET.ParseError) as exc:
        return [check("editable SVG parses", False, str(exc))]
    tags = [element.tag.rsplit("}", 1)[-1] for element in root.iter()]
    texts = [element for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "text"]
    groups = [element for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "g"]
    ids = [element.get("id") for element in root.iter() if element.get("id")]
    images = [element for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "image"]
    minimum_text = 1 if graph.get("mode") == "edit" else len(graph.get("entities", []))
    checks = [
        check("editable SVG parses", True, f"{svg.stat().st_size} bytes."),
        check("SVG text remains editable", len(texts) >= minimum_text, f"{len(texts)} text elements; required minimum={minimum_text}."),
        check("SVG is layered and element-addressable", len(groups) >= 2 and len(ids) >= minimum_text, f"{len(groups)} groups, {len(ids)} IDs."),
        check("generated SVG does not substitute a raster", not images or graph.get("mode") == "edit", f"{len(images)} embedded image elements; generated pathway figures permit none."),
    ]
    by_id = {element.get("id"): element for element in root.iter() if element.get("id")}
    if graph.get("mode") != "edit":
        missing_marks = []
        for index, edge in enumerate(graph.get("edges", []), start=1):
            edge_id = str(edge.get("id") or f"edge-{index}")
            if f"edge-{edge_id}" not in by_id:
                missing_marks.append(f"edge-{edge_id}")
            terminal = graph.get("legend_encoding", {}).get("edge_styles", {}).get(edge.get("kind"), {}).get("terminal")
            if terminal in {"arrow", "tee"} and f"terminal-{edge_id}" not in by_id:
                missing_marks.append(f"terminal-{edge_id}")
        checks.append(check("SVG relation paths and explicit terminals exist", not missing_marks, f"Missing={missing_marks}; arrows/tees use geometry, not renderer-dependent markers."))
        face_errors = []
        for entity in graph.get("entities", []):
            label = by_id.get(f"label-{entity.get('id')}")
            expected = "italic" if entity.get("kind") == "gene" else "normal"
            if label is None or label.get("font-style") != expected:
                face_errors.append(entity.get("id"))
        checks.append(check("SVG gene/protein font styles match entity kinds", not face_errors, f"Invalid labels={face_errors}"))
        legend = by_id.get("legend")
        checks.append(check("legend generated from encoding table", legend is not None and legend.get("data-generated-from") == "legend_encoding.json", "Legend group carries its encoding provenance."))
    return checks


def combine_status(checks: list[dict[str, Any]], missing: list[dict[str, Any]], base_blocked: bool = False) -> str:
    if base_blocked:
        return "blocked"
    failures = [item for item in checks if item.get("result") == "fail"]
    if missing:
        return "blocked"
    return "incomplete" if failures else "complete"


def verification_report(checks: list[dict[str, Any]], case_id: Any) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for item in checks:
        result = str(item.get("result", "unknown"))
        counts[result] = counts.get(result, 0) + 1
    return {"case_id": case_id, "counts": counts, "checks": checks}
