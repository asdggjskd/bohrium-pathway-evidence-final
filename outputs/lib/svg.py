"""Deterministic, layered SVG layout for evidence-bound biological graphs."""
from __future__ import annotations

import copy
import html
import math
from pathlib import Path
from typing import Any

from fonts import measure_text


ALLOWED_EDGES = ("activate", "inhibit", "bind", "modify", "transport")


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _num(value: Any, digits: int = 2) -> str:
    return f"{float(value):.{digits}f}".rstrip("0").rstrip(".")


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def effective_encoding(graph: dict[str, Any], template: dict[str, Any]) -> dict[str, Any]:
    supplied = graph.get("legend_encoding") if isinstance(graph.get("legend_encoding"), dict) else {}
    encoding = copy.deepcopy(supplied)
    shapes = copy.deepcopy(template.get("entity_shapes", {}))
    shapes.update(encoding.get("entity_shapes", {}))
    styles = copy.deepcopy(template.get("edge_styles", {}))
    styles.update(encoding.get("edge_styles", {}))
    encoding["entity_shapes"] = shapes
    encoding["edge_styles"] = styles
    channels = list(encoding.get("channels", []))
    existing = {str(item.get("visual_channel")) for item in channels if isinstance(item, dict)}
    defaults = [
        {"visual_channel": "node.shape_and_font", "data_field": "entities[].kind", "encoding": "entity_shapes", "label": "Entity class"},
        {"visual_channel": "edge.stroke_dash_and_terminal", "data_field": "edges[].kind", "encoding": "edge_styles", "label": "Interaction type"},
    ]
    for item in reversed(defaults):
        if item["visual_channel"] not in existing:
            channels.insert(0, item)
    encoding["channels"] = channels
    return encoding


def _channel(encoding: dict[str, Any], prefix: str) -> dict[str, Any] | None:
    for item in encoding.get("channels", []):
        if isinstance(item, dict) and str(item.get("visual_channel", "")).startswith(prefix):
            return item
    return None


def _wrap_label(text: str, font_path: str | None, size: float = 21.0, max_width: float = 180.0) -> list[str]:
    text = str(text)
    if measure_text(text, size, font_path) <= max_width:
        return [text]
    lines: list[str] = []
    current = ""
    for char in text:
        candidate = current + char
        if current and measure_text(candidate, size, font_path) > max_width:
            lines.append(current.strip())
            current = char.lstrip() if char == " " else char
        else:
            current = candidate
    if current:
        lines.append(current.strip())
    # Never replace source nomenclature with an ellipsis; node height grows instead.
    return lines or [text]


def _flow_metrics(graph: dict[str, Any], zones: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, int]]:
    """Return ranks and a branch-coherent topological sequence, excluding feedback."""
    entities = [item for item in graph.get("entities", []) if isinstance(item, dict)]
    order = {str(item.get("id")): index for index, item in enumerate(entities)}
    zone_order = {str(zone.get("id")): index for index, zone in enumerate(zones)}
    entity_map = {str(item.get("id")): item for item in entities}
    indegree = {str(item.get("id")): 0 for item in entities}
    adjacency: dict[str, list[str]] = {str(item.get("id")): [] for item in entities}
    for edge in graph.get("edges", []):
        if not isinstance(edge, dict):
            continue
        src, dst = str(edge.get("src")), str(edge.get("dst"))
        if src not in entity_map or dst not in entity_map or src == dst:
            continue
        source_zone = str(entity_map[src].get("compartment"))
        target_zone = str(entity_map[dst].get("compartment"))
        backward_zone = zone_order.get(target_zone, 0) < zone_order.get(source_zone, 0)
        if edge.get("feedback") or backward_zone:
            continue
        adjacency[src].append(dst)
        indegree[dst] += 1
    # DFS priority keeps a branch together; the subsequent Kahn pass preserves topology at convergence.
    roots = [str(item.get("id")) for item in entities if indegree[str(item.get("id"))] == 0]
    preorder: list[str] = []
    seen: set[str] = set()
    for root in roots + [str(item.get("id")) for item in entities]:
        if root in seen:
            continue
        stack = [root]
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            preorder.append(node)
            stack.extend(reversed(adjacency[node]))
    priority = {item: index for index, item in enumerate(preorder)}
    ranks = {str(item.get("id")): 0 for item in entities}
    queue = [item for item in roots]
    sequence: list[str] = []
    while queue:
        queue.sort(key=lambda item: (priority.get(item, len(priority)), order.get(item, 0)))
        src = queue.pop(0)
        sequence.append(src)
        for dst in adjacency[src]:
            ranks[dst] = max(ranks[dst], ranks[src] + 1)
            indegree[dst] -= 1
            if indegree[dst] == 0:
                queue.append(dst)
    # Unmarked cycles remain visible in deterministic input/DFS order and require visual review.
    sequence.extend(item for item in preorder if item not in set(sequence))
    return ranks, {item: index for index, item in enumerate(sequence)}


def _pack_rows(members: list[dict[str, Any]], width: float, gap: float = 54.0) -> list[list[dict[str, Any]]]:
    """Wrap only non-membrane automatic zones; never shrink labels to force one row."""
    if not members:
        return []
    available = max(280.0, width - 200.0 - 80.0)
    rows: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0.0
    for member in members:
        member_width = float(member["width"])
        proposed = member_width if not current else used + gap + member_width
        if current and proposed > available:
            rows.append(current)
            current = []
            used = 0.0
            proposed = member_width
        current.append(member)
        used = proposed
    if current:
        rows.append(current)
    return rows


def prepare_layout(graph: dict[str, Any], template: dict[str, Any], font: dict[str, Any]) -> dict[str, Any]:
    """Flow-ranked, adaptive-row layout with explicit-coordinate and membrane safeguards."""
    canvas = graph.setdefault("canvas", copy.deepcopy(template.get("canvas", {"width": 1440, "height": 1100})))
    width = max(700.0, float(canvas.get("width", 1440)))
    height = max(620.0, float(canvas.get("height", 1100)))
    zones = graph.get("zones") or copy.deepcopy(template.get("zones", []))
    graph["zones"] = zones
    graph["legend_encoding"] = effective_encoding(graph, template)
    size_channel = _channel(graph["legend_encoding"], "node.size")
    size_values = [_number(item.get("size_value")) for item in graph.get("entities", [])]
    observed_sizes = [value for value in size_values if value is not None]
    font_path = font.get("path")
    labels: dict[str, list[str]] = {}
    per_zone: dict[str, list[dict[str, Any]]] = {str(zone.get("id")): [] for zone in zones}
    input_order: dict[str, int] = {}
    for index, entity in enumerate(graph.get("entities", []), start=1):
        entity["id"] = str(entity.get("id") or f"entity-{index}")
        entity["name"] = str(entity.get("name") or entity["id"])
        input_order[entity["id"]] = index
        lines = _wrap_label(entity["name"], font_path)
        labels[entity["id"]] = lines
        measured = max((measure_text(line, 21, font_path) for line in lines), default=90)
        entity["width"] = float(entity.get("width") or min(240, max(128, measured + (42 if entity.get("transmembrane") else 52))))
        entity["height"] = float(entity.get("height") or max(68, 30 + len(lines) * 26))
        if entity.get("transmembrane"):
            entity["height"] = max(96, entity["height"])
        if entity.get("kind") == "cell":
            entity["height"] = max(90, entity["height"])
        if size_channel and size_channel.get("data_field") == "entities[].size_value" and index - 1 < len(size_values):
            size_value = size_values[index - 1]
            if size_value is not None and observed_sizes:
                minimum, maximum = min(observed_sizes), max(observed_sizes)
                ratio = 0.5 if maximum == minimum else (size_value - minimum) / (maximum - minimum)
                scale_factor = 0.8 + 0.45 * min(1.0, max(0.0, ratio))
                entity["width"] *= scale_factor
                entity["height"] *= scale_factor
        per_zone.setdefault(str(entity.get("compartment")), []).append(entity)
    ranks, flow_sequence = _flow_metrics(graph, zones)
    for zone_id, members in per_zone.items():
        per_zone[zone_id] = sorted(members, key=lambda item: (flow_sequence.get(str(item.get("id")), len(flow_sequence)), input_order.get(str(item.get("id")), 0), str(item.get("id"))))
    explicit_zones = {
        zone_id for zone_id, members in per_zone.items()
        if any(item.get("x") is not None or item.get("y") is not None for item in members)
    }
    required_width = width
    for zone in zones:
        zone_id = str(zone.get("id"))
        members = per_zone.get(zone_id, [])
        role = str(zone.get("role", zone_id or "custom"))
        if role == "membrane" or zone_id in explicit_zones:
            needed = 200 + 120 + sum(float(item["width"]) for item in members) + max(0, len(members) - 1) * 54
        else:
            widest = max((float(item["width"]) for item in members), default=128.0)
            needed = 200 + 80 + widest
        required_width = max(required_width, needed)
        for item in members:
            if item.get("x") is not None:
                required_width = max(required_width, float(item["x"]) + float(item["width"]) / 2 + 80)
    width = required_width
    title_height = 96.0
    legend_height = 290.0
    available_zone_height = max(360.0, height - title_height - legend_height - 30)
    default_heights = [float(zone.get("height") or 160) for zone in zones]
    total = sum(default_heights) or available_zone_height
    scale = available_zone_height / total
    minimum_heights = []
    for index, zone in enumerate(zones):
        role = str(zone.get("role", zone.get("id", "custom")))
        minimum = default_heights[index] * scale
        minimum_heights.append(max(62.0 if role == "membrane" else 90.0, minimum))
    y = title_height
    layout_rows: list[dict[str, Any]] = []
    for index, zone in enumerate(zones):
        zone_id = str(zone.get("id"))
        role = str(zone.get("role", zone_id or "custom"))
        members = per_zone.get(zone_id, [])
        zone["_index"] = index
        zone["_y"] = y
        gap = 54.0
        automatic = zone_id not in explicit_zones
        rows = [members] if members and (role == "membrane" or not automatic) else _pack_rows(members, width, gap)
        row_heights = [max(float(item["height"]) for item in row) for row in rows]
        stack_height = sum(row_heights) + max(0, len(rows) - 1) * 104.0
        zone_height = minimum_heights[index] if role == "membrane" else max(minimum_heights[index], stack_height + 72.0)
        zone["_height"] = zone_height
        row_cursor = y + (zone_height - stack_height) / 2
        for row_index, row in enumerate(rows, start=1):
            row_height = row_heights[row_index - 1]
            used = sum(float(item["width"]) for item in row) + max(0, len(row) - 1) * gap
            cursor = max(200.0, (width - used) / 2)
            for member in row:
                member["x"] = float(member["x"]) if member.get("x") is not None else cursor + member["width"] / 2
                member["y"] = float(member["y"]) if member.get("y") is not None else row_cursor + row_height / 2
                member["_zone_index"] = index
                member["_zone_top"] = y
                member["_layout_row"] = row_index
                cursor += member["width"] + gap
            layout_rows.append({
                "zone": zone_id,
                "row": row_index,
                "entity_ids": [str(item.get("id")) for item in row],
                "y": row_cursor + row_height / 2,
            })
            row_cursor += row_height + 104.0
        # Empty zones still receive geometry; explicit coordinates are never recalculated.
        for member in members:
            member.setdefault("_zone_index", index)
            member.setdefault("_zone_top", y)
        y += zone_height
    graph["canvas"]["width"] = width
    graph["canvas"]["height"] = max(height, y + legend_height + 30)
    graph["legend_encoding"] = effective_encoding(graph, template)
    return {
        "algorithm": "branch-coherent flow-ranked adaptive rows v17",
        "flow_ranks": ranks,
        "flow_order": sorted(flow_sequence, key=flow_sequence.get),
        "rows": layout_rows,
        "explicit_zones": sorted(explicit_zones),
        "title_height": title_height,
        "legend_y": y + 18,
        "legend_height": legend_height,
        "plot_left": 150.0,
        "plot_right": width - 80.0,
        "labels": labels,
        "entity_count": len(graph.get("entities", [])),
        "edge_count": len(graph.get("edges", [])),
        "zone_count": len(zones),
    }


def _rgb(color: str) -> tuple[int, int, int] | None:
    value = str(color).lstrip("#")
    if len(value) != 6:
        return None
    try:
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))  # type: ignore
    except ValueError:
        return None


def _mix(low: str, high: str, amount: float) -> str:
    a, b = _rgb(low), _rgb(high)
    if not a or not b:
        return low
    amount = min(1.0, max(0.0, amount))
    return "#" + "".join(f"{round(a[i] + (b[i] - a[i]) * amount):02x}" for i in range(3))


def _fills(graph: dict[str, Any]) -> dict[str, str]:
    encoding = graph["legend_encoding"]
    channel = _channel(encoding, "node.fill")
    shapes = encoding["entity_shapes"]
    entities = graph.get("entities", [])
    if not channel:
        return {item["id"]: shapes.get(item.get("kind"), {}).get("fill", "#e8edf2") for item in entities}
    if channel.get("data_field") != "entities[].expression":
        return {item["id"]: "#e8edf2" for item in entities}
    values = [_number(item.get("expression")) for item in entities]
    observed = [value for value in values if value is not None]
    definition = channel.get("encoding") if isinstance(channel.get("encoding"), dict) else {}
    low = str(definition.get("low_color", "#e8eef5"))
    high = str(definition.get("high_color", "#2978a0"))
    result = {}
    for item, value in zip(entities, values):
        if value is None or not observed:
            result[item["id"]] = str(definition.get("missing_color", "#e8edf2"))
        else:
            minimum, maximum = min(observed), max(observed)
            proportion = 0.5 if maximum == minimum else (value - minimum) / (maximum - minimum)
            result[item["id"]] = _mix(low, high, proportion)
    return result


def _edge_width(edge: dict[str, Any], graph: dict[str, Any]) -> float:
    style = graph["legend_encoding"]["edge_styles"].get(edge.get("kind"), {})
    base = float(style.get("width", 2.4))
    channel = _channel(graph["legend_encoding"], "edge.stroke_width")
    if not channel or channel.get("data_field") != "edges[].evidence_strength":
        return base
    value = _number(edge.get("evidence_strength"))
    if value is not None:
        definition = channel.get("encoding") if isinstance(channel.get("encoding"), dict) else {}
        observed = [_number(item.get("evidence_strength")) for item in graph.get("edges", [])]
        observed = [item for item in observed if item is not None]
        minimum = float(definition.get("minimum", min(observed) if observed else 0.0))
        maximum = float(definition.get("maximum", max(observed) if observed else 1.0))
        ratio = 0.5 if maximum == minimum else min(1.0, max(0.0, (value - minimum) / (maximum - minimum)))
        return float(definition.get("min_width", 1.4)) + ratio * (float(definition.get("max_width", 5.2)) - float(definition.get("min_width", 1.4)))
    categorical = {"low": 1.5, "medium": 2.8, "moderate": 2.8, "high": 4.8, "strong": 4.8}
    return categorical.get(str(edge.get("evidence_strength", "")).casefold(), base)


def _anchor_pair(source: dict[str, Any], target: dict[str, Any]) -> tuple[float, float, float, float]:
    sx, sy, tx, ty = source["x"], source["y"], target["x"], target["y"]
    if abs(ty - sy) < 24:
        if tx >= sx:
            return sx + source["width"] / 2, sy - 8, tx - target["width"] / 2, ty - 8
        return sx - source["width"] / 2, sy - 8, tx + target["width"] / 2, ty - 8
    if ty > sy:
        return sx, sy + source["height"] / 2, tx, ty - target["height"] / 2
    return sx, sy - source["height"] / 2, tx, ty + target["height"] / 2


def _edge_geometry(edge: dict[str, Any], source: dict[str, Any], target: dict[str, Any], width: float, gutter: float) -> tuple[str, float, float]:
    sx, sy, tx, ty = _anchor_pair(source, target)
    feedback = bool(edge.get("feedback")) or target.get("_zone_index", 0) < source.get("_zone_index", 0)
    if feedback and abs(source["y"] - target["y"]) < 24:
        # Same-zone feedback arches above the row instead of crossing intermediate nodes.
        sx = source["x"]
        tx = target["x"]
        sy = source["y"] - source["height"] / 2
        ty = target["y"] - target["height"] / 2
        arch = max(95, min(190, abs(tx - sx) * 0.3))
        clearance = max(28.0, min(sy, ty) - float(source.get("_zone_top", 0)) - 16.0)
        arch = min(arch, clearance)
        path = f"M {_num(sx)} {_num(sy)} C {_num(sx)} {_num(sy-arch)}, {_num(tx)} {_num(ty-arch)}, {_num(tx)} {_num(ty)}"
        return path, (sx + tx) / 2, min(sy, ty) - arch * 0.72
    if feedback:
        start_x = source["x"] + source["width"] / 2
        target_top = target["y"] - target["height"] / 2
        clear_y = target_top - 32
        # Use the outer corridor, then enter from above; never draw horizontally through a target row.
        edge["_feedback_route"] = "perimeter_top"
        path = (
            f"M {_num(start_x)} {_num(source['y'])} L {_num(gutter)} {_num(source['y'])} "
            f"L {_num(gutter)} {_num(clear_y)} L {_num(target['x'])} {_num(clear_y)} L {_num(target['x'])} {_num(target_top)}"
        )
        return path, max(220.0, width - 190.0), (source["y"] + target_top) / 2 - 8
    if abs(source["y"] - target["y"]) < 24:
        arch = max(40, min(120, abs(tx - sx) * 0.25))
        clearance = max(28.0, min(sy, ty) - float(source.get("_zone_top", 0)) - 16.0)
        arch = min(arch, clearance)
        path = f"M {_num(sx)} {_num(sy)} C {_num(sx)} {_num(sy - arch)}, {_num(tx)} {_num(ty - arch)}, {_num(tx)} {_num(ty)}"
        return path, (sx + tx) / 2, min(sy, ty) - arch * 0.72
    bend = abs(ty - sy) * 0.42
    c1 = sy + bend if ty > sy else sy - bend
    c2 = ty - bend if ty > sy else ty + bend
    path = f"M {_num(sx)} {_num(sy)} C {_num(sx)} {_num(c1)}, {_num(tx)} {_num(c2)}, {_num(tx)} {_num(ty)}"
    return path, (sx + tx) / 2, (sy + ty) / 2 - 10


def _wave_path(sx: float, sy: float, tx: float, ty: float) -> str:
    distance = math.hypot(tx - sx, ty - sy)
    if distance == 0:
        return f"M {_num(sx)} {_num(sy)}"
    steps = max(12, round(distance / 9))
    dx, dy = (tx - sx) / distance, (ty - sy) / distance
    nx, ny = -dy, dx
    points = []
    for index in range(steps + 1):
        ratio = index / steps
        amplitude = 4.5 * math.sin(ratio * distance / 18 * math.pi)
        x = sx + (tx - sx) * ratio + nx * amplitude
        y = sy + (ty - sy) * ratio + ny * amplitude
        points.append((x, y))
    return "M " + " L ".join(f"{_num(x)} {_num(y)}" for x, y in points)


def _explicit_terminal(element_id: str, terminal: str, tx: float, ty: float, ux: float, uy: float, color: str) -> str:
    """Draw arrow/tee geometry explicitly so renderers without SVG marker support remain faithful."""
    length = math.hypot(ux, uy)
    if length == 0 or terminal == "none":
        return ""
    ux, uy = ux / length, uy / length
    px, py = -uy, ux
    if terminal == "arrow":
        base_x, base_y = tx - ux * 15, ty - uy * 15
        points = [
            (tx, ty),
            (base_x + px * 7, base_y + py * 7),
            (base_x - px * 7, base_y - py * 7),
        ]
        return f'<polygon id="terminal-{_esc(element_id)}" points="' + " ".join(f"{_num(x)},{_num(y)}" for x, y in points) + f'" fill="{_esc(color)}" stroke="none"/>'
    if terminal == "tee":
        cx, cy = tx - ux * 2, ty - uy * 2
        return f'<line id="terminal-{_esc(element_id)}" x1="{_num(cx+px*11)}" y1="{_num(cy+py*11)}" x2="{_num(cx-px*11)}" y2="{_num(cy-py*11)}" stroke="{_esc(color)}" stroke-width="3.2"/>'
    return ""


def _node_shape(entity: dict[str, Any], encoding: dict[str, Any], fill: str) -> str:
    x, y, w, h = entity["x"], entity["y"], entity["width"], entity["height"]
    kind = entity.get("kind")
    shape = encoding["entity_shapes"].get(kind, {}).get("shape", "rounded_rectangle")
    common = f'id="shape-{_esc(entity["id"])}" fill="{_esc(fill)}" stroke="#263746" stroke-width="1.8"'
    parts = []
    if shape == "parallelogram":
        skew = min(22, w * 0.15)
        points = f"{_num(x-w/2+skew)},{_num(y-h/2)} {_num(x+w/2)},{_num(y-h/2)} {_num(x+w/2-skew)},{_num(y+h/2)} {_num(x-w/2)},{_num(y+h/2)}"
        parts.append(f'<polygon {common} points="{points}"/>')
    elif shape == "hexagon":
        points = f"{_num(x-w/2+24)},{_num(y-h/2)} {_num(x+w/2-24)},{_num(y-h/2)} {_num(x+w/2)},{_num(y)} {_num(x+w/2-24)},{_num(y+h/2)} {_num(x-w/2+24)},{_num(y+h/2)} {_num(x-w/2)},{_num(y)}"
        parts.append(f'<polygon {common} points="{points}"/>')
    elif shape == "ellipse":
        parts.append(f'<ellipse {common} cx="{_num(x)}" cy="{_num(y)}" rx="{_num(w/2)}" ry="{_num(h/2)}"/>')
    elif shape == "rectangle":
        parts.append(f'<rect {common} x="{_num(x-w/2)}" y="{_num(y-h/2)}" width="{_num(w)}" height="{_num(h)}"/>')
    else:
        parts.append(f'<rect {common} x="{_num(x-w/2)}" y="{_num(y-h/2)}" width="{_num(w)}" height="{_num(h)}" rx="{_num(18 if not entity.get("transmembrane") else 30)}"/>')
    if entity.get("transmembrane"):
        parts.append(f'<ellipse id="shape-{_esc(entity["id"])}-outer-lobe" cx="{_num(x)}" cy="{_num(y-h/2)}" rx="{_num(w*0.28)}" ry="10" fill="{_esc(fill)}" stroke="#263746" stroke-width="1.5"/>')
        parts.append(f'<ellipse id="shape-{_esc(entity["id"])}-inner-lobe" cx="{_num(x)}" cy="{_num(y+h/2)}" rx="{_num(w*0.28)}" ry="10" fill="{_esc(fill)}" stroke="#263746" stroke-width="1.5"/>')
    return "\n".join(parts)


def _legend(graph: dict[str, Any], geom: dict[str, Any], fills: dict[str, str], family: str) -> str:
    encoding = graph["legend_encoding"]
    x0, y0, total_width = 48.0, geom["legend_y"], graph["canvas"]["width"] - 96
    half = total_width / 2
    parts = [f'<g id="legend" data-generated-from="legend_encoding.json" font-family="{_esc(family)}, Arial, sans-serif">', f'<rect id="legend-background" x="{_num(x0)}" y="{_num(y0)}" width="{_num(total_width)}" height="238" rx="14" fill="#ffffff" stroke="#aebbc5" stroke-width="1.2"/>']
    parts.append(f'<text id="legend-title" x="{_num(x0+18)}" y="{_num(y0+27)}" font-size="20" font-weight="700" fill="#17212b">Legend (generated from encoding table)</text>')
    kinds = list(dict.fromkeys(item.get("kind") for item in graph.get("entities", [])))
    edges = list(dict.fromkeys(item.get("kind") for item in graph.get("edges", []) if item.get("kind") in ALLOWED_EDGES))
    parts.append(f'<text x="{_num(x0+18)}" y="{_num(y0+54)}" font-size="15" font-weight="700" fill="#435363">Entity class → shape; gene label → italic</text>')
    for index, kind in enumerate(kinds):
        y = y0 + 80 + index * 22
        shape = encoding["entity_shapes"].get(kind, {})
        symbol = "◆" if shape.get("shape") == "parallelogram" else ("⬡" if shape.get("shape") == "hexagon" else ("●" if shape.get("shape") == "ellipse" else ("■" if shape.get("shape") == "rectangle" else "▢")))
        font_style = "italic" if kind == "gene" else "normal"
        parts.append(f'<text id="legend-entity-{_esc(kind)}" x="{_num(x0+24)}" y="{_num(y)}" font-size="16" fill="#17212b"><tspan font-style="{font_style}">{symbol}</tspan><tspan dx="10">{_esc(kind)}</tspan></text>')
    right_x = x0 + half
    parts.append(f'<text x="{_num(right_x)}" y="{_num(y0+54)}" font-size="15" font-weight="700" fill="#435363">Interaction kind → line and terminal</text>')
    for index, kind in enumerate(edges):
        style = encoding["edge_styles"].get(kind, {})
        y = y0 + 80 + index * 22
        dash = f' stroke-dasharray="{_esc(style["dash"])}"' if style.get("dash") else ""
        stroke = str(style.get("stroke", "#333"))
        if style.get("path") == "wave":
            parts.append(f'<path id="legend-edge-{_esc(kind)}" d="{_wave_path(right_x+4, y-5, right_x+55, y-5)}" fill="none" stroke="{_esc(stroke)}" stroke-width="{_num(style.get("width", 2.4))}"/>')
        else:
            parts.append(f'<line id="legend-edge-{_esc(kind)}" x1="{_num(right_x+4)}" y1="{_num(y-5)}" x2="{_num(right_x+55)}" y2="{_num(y-5)}" stroke="{_esc(stroke)}" stroke-width="{_num(style.get("width", 2.4))}"{dash}/>')
        parts.append(_explicit_terminal(f"legend-{kind}", str(style.get("terminal", "none")), right_x + 62, y - 5, 1, 0, stroke))
        parts.append(f'<text x="{_num(right_x+74)}" y="{_num(y)}" font-size="15" fill="#17212b">{_esc(kind)}</text>')
    quantitative = [item for item in encoding.get("channels", []) if str(item.get("visual_channel", "")).startswith(("node.fill", "edge.stroke_width", "node.size"))]
    notes = []
    for channel in quantitative:
        field = channel.get("data_field")
        if field == "entities[].expression":
            values = [_number(item.get("expression")) for item in graph.get("entities", [])]
            observed = [value for value in values if value is not None]
            notes.append("Fill = expression: " + (f"linear [{min(observed):g}, {max(observed):g}]; missing = neutral" if observed else "no supplied values; neutral"))
        elif field == "edges[].evidence_strength":
            observed = [item.get("evidence_strength") for item in graph.get("edges", []) if item.get("evidence_strength") not in (None, "")]
            notes.append("Width = evidence_strength: " + ("declared source values" if observed else "no supplied values; relation-kind defaults"))
        elif field == "entities[].size_value":
            notes.append("Node size = size_value: supplied numeric values only")
        else:
            notes.append(f"{channel.get('visual_channel')} = {field}")
    if not notes:
        notes = ["No quantitative visual channels declared."]
    for index, note in enumerate(notes[:3]):
        parts.append(f'<text id="legend-data-channel-{index+1}" x="{_num(x0+18)}" y="{_num(y0+196+index*16)}" font-size="13" fill="#526272">{_esc(note)}</text>')
    parts.append("</g>")
    return "\n".join(parts)


def render_svg(graph: dict[str, Any], template: dict[str, Any], font: dict[str, Any], output: Path) -> dict[str, Any]:
    geom = prepare_layout(graph, template, font)
    encoding = graph["legend_encoding"]
    width, height = graph["canvas"]["width"], graph["canvas"]["height"]
    fills = _fills(graph)
    entities = {item["id"]: item for item in graph.get("entities", [])}
    family = str(font.get("family") or "DejaVu Sans").replace("'", "")
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(width)}" height="{_num(height)}" viewBox="0 0 {_num(width)} {_num(height)}" role="img" aria-label="{_esc(graph.get("title", "Biological mechanism"))}" data-case-id="{_esc(graph.get("case_id"))}" font-family="{_esc(family)}, Arial, sans-serif">',
        "<defs>",
    ]
    for kind, style in encoding["edge_styles"].items():
        if style.get("terminal") == "arrow":
            parts.append(f'<marker id="arrow-{_esc(kind)}" markerWidth="18" markerHeight="18" refX="15" refY="8" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 18 16"><path d="M 1 1 L 16 8 L 1 15 z" fill="{_esc(style.get("stroke", "#333"))}"/></marker>')
            parts.append(f'<marker id="legend-arrow-{_esc(kind)}" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 12 12"><path d="M 1 1 L 11 6 L 1 11 z" fill="{_esc(style.get("stroke", "#333"))}"/></marker>')
        elif style.get("terminal") == "tee":
            parts.append(f'<marker id="tee-{_esc(kind)}" markerWidth="18" markerHeight="26" refX="5" refY="13" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 18 26"><path d="M 5 2 L 5 24" stroke="{_esc(style.get("stroke", "#333"))}" stroke-width="3"/></marker>')
    parts.extend(["</defs>", '<g id="background">', f'<rect id="canvas-background" x="0" y="0" width="{_num(width)}" height="{_num(height)}" fill="{_esc(graph["canvas"].get("background", "#ffffff"))}"/>', "</g>"])
    parts.append('<g id="titles">')
    parts.append(f'<text id="figure-title" x="48" y="50" font-family="{_esc(family)}, Arial, sans-serif" font-size="30" font-weight="700" fill="#17212b">{_esc(graph.get("title", "Biological mechanism"))}</text>')
    parts.append(f'<text id="figure-subtitle" x="48" y="77" font-family="{_esc(family)}, Arial, sans-serif" font-size="14" fill="#607080">Source-bound graph • {len(entities)} entities • {len(graph.get("edges", []))} directed/undirected relation encodings • details in evidence tables</text>')
    parts.append("</g>")
    parts.append('<g id="zones">')
    palette = template.get("palette", {})
    for zone in graph["zones"]:
        role = str(zone.get("role", zone.get("id", "custom")))
        zy, zh = zone["_y"], zone["_height"]
        color = palette.get(role, "#f5f6f7")
        parts.append(f'<g id="zone-{_esc(zone.get("id"))}" data-zone-role="{_esc(role)}">')
        parts.append(f'<rect id="zone-bg-{_esc(zone.get("id"))}" x="34" y="{_num(zy)}" width="{_num(width-68)}" height="{_num(zh)}" fill="{_esc(color)}" stroke="#d2dbe2" stroke-width="1"/>')
        parts.append(f'<text id="zone-label-{_esc(zone.get("id"))}" x="52" y="{_num(zy+zh/2)}" font-family="{_esc(family)}, Arial, sans-serif" font-size="16" font-weight="700" fill="#526272">{_esc(zone.get("label", zone.get("id")))}</text>')
        if role == "membrane":
            parts.append(f'<line id="membrane-leaflet-outer" x1="174" y1="{_num(zy+zh/2-14)}" x2="{_num(width-50)}" y2="{_num(zy+zh/2-14)}" stroke="#c6a75d" stroke-width="3"/>')
            parts.append(f'<line id="membrane-leaflet-inner" x1="174" y1="{_num(zy+zh/2+14)}" x2="{_num(width-50)}" y2="{_num(zy+zh/2+14)}" stroke="#c6a75d" stroke-width="3"/>')
        parts.append("</g>")
    parts.append("</g>")
    parts.append('<g id="edges" fill="none" stroke-linecap="round" stroke-linejoin="round">')
    label_parts = ['<g id="edge-labels">']
    for index, edge in enumerate(graph.get("edges", []), start=1):
        edge_id = str(edge.get("id") or f"edge-{index}")
        edge["id"] = edge_id
        source, target = entities.get(str(edge.get("src"))), entities.get(str(edge.get("dst")))
        if source is None or target is None:
            continue
        style = encoding["edge_styles"].get(edge.get("kind"), {})
        sx, sy, tx, ty = _anchor_pair(source, target)
        d, label_x, label_y = _edge_geometry(edge, source, target, width, width - 34)
        if style.get("path") == "wave" and not edge.get("feedback") and target.get("_zone_index", 0) >= source.get("_zone_index", 0):
            d = _wave_path(sx, sy, tx, ty)
        feedback = bool(edge.get("feedback")) or target.get("_zone_index", 0) < source.get("_zone_index", 0)
        if feedback and abs(source["y"] - target["y"]) < 24:
            tx, ty, ux, uy = target["x"], target["y"] - target["height"] / 2, 0, 1
        elif feedback and edge.get("_feedback_route") == "perimeter_top":
            tx, ty, ux, uy = target["x"], target["y"] - target["height"] / 2, 0, 1
        elif feedback:
            tx, ty, ux, uy = target["x"] + target["width"] / 2, target["y"], -1, 0
        else:
            ux, uy = 0, (1 if ty >= sy else -1)
        dash = f' stroke-dasharray="{_esc(style["dash"])}"' if style.get("dash") else ""
        parts.append(f'<path id="edge-{_esc(edge_id)}" data-src="{_esc(edge.get("src"))}" data-dst="{_esc(edge.get("dst"))}" data-kind="{_esc(edge.get("kind"))}" d="{d}" stroke="{_esc(style.get("stroke", "#333333"))}" stroke-width="{_num(_edge_width(edge, graph))}"{dash}/>')
        parts.append(_explicit_terminal(edge_id, str(style.get("terminal", "none")), tx, ty, ux, uy, str(style.get("stroke", "#333333"))))
        if edge.get("label"):
            label = str(edge["label"])
            lw = measure_text(label, 15, font.get("path")) + 12
            label_parts.append(f'<rect id="edge-label-bg-{_esc(edge_id)}" x="{_num(label_x-lw/2)}" y="{_num(label_y-17)}" width="{_num(lw)}" height="22" rx="5" fill="#ffffff" fill-opacity="0.94"/>')
            label_parts.append(f'<text id="edge-label-{_esc(edge_id)}" x="{_num(label_x)}" y="{_num(label_y)}" text-anchor="middle" font-family="{_esc(family)}, Arial, sans-serif" font-size="15" fill="#435363">{_esc(label)}</text>')
    parts.append("</g>")
    parts.extend(label_parts)
    parts.append("</g>")
    parts.append('<g id="nodes">')
    for entity in graph.get("entities", []):
        parts.append(f'<g id="node-{_esc(entity["id"])}" data-entity-id="{_esc(entity["id"])}" data-kind="{_esc(entity.get("kind"))}" data-compartment="{_esc(entity.get("compartment"))}" data-transmembrane="{str(bool(entity.get("transmembrane"))).lower()}">')
        parts.append(_node_shape(entity, encoding, fills[entity["id"]]))
        parts.append("</g>")
    parts.append("</g>")
    parts.append('<g id="labels">')
    for entity in graph.get("entities", []):
        entity_id = entity["id"]
        kind = entity.get("kind")
        font_style = "italic" if kind == "gene" else "normal"
        lines = geom["labels"].get(entity_id, [entity["name"]])
        start_y = entity["y"] - (len(lines) - 1) * 13 + 7
        parts.append(f'<text id="label-{_esc(entity_id)}" data-label-for="{_esc(entity_id)}" x="{_num(entity["x"])}" y="{_num(start_y)}" text-anchor="middle" font-family="{_esc(family)}, Arial, sans-serif" font-size="21" font-style="{font_style}" fill="#17212b">')
        for line_index, line in enumerate(lines):
            parts.append(f'<tspan x="{_num(entity["x"])}" dy="{_num(0 if line_index == 0 else 26)}">{_esc(line)}</tspan>')
        parts.append("</text>")
        if entity.get("transmembrane") and entity.get("n_terminus"):
            n_out = str(entity.get("n_terminus")) == "extracellular"
            ny = entity["y"] - entity["height"] / 2 - 14 if n_out else entity["y"] + entity["height"] / 2 + 25
            parts.append(f'<text id="topology-{_esc(entity_id)}" x="{_num(entity["x"]+entity["width"]*0.32)}" y="{_num(ny)}" font-family="{_esc(family)}, Arial, sans-serif" font-size="14" font-weight="700" fill="#526272">N</text>')
    parts.append("</g>")
    parts.append(_legend(graph, geom, fills, family))
    parts.append("</svg>")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(parts) + "\n", encoding="utf-8", newline="\n")
    return geom
