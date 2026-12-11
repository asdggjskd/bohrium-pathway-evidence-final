"""True SVG/PDF/PNG exports with recorded renderer degradation."""
from __future__ import annotations

import math
import os
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _run(command: list[str], timeout: int = 120, cwd: Path | None = None) -> tuple[bool, str]:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=str(cwd) if cwd else None, check=False)
        detail = (proc.stdout + "\n" + proc.stderr).strip()
        return proc.returncode == 0, detail[-1600:]
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def _dash_value(element: ET.Element) -> str | None:
    declared = element.get("stroke-dasharray")
    if declared:
        return declared
    style = element.get("style", "")
    for declaration in style.split(";"):
        key, separator, value = declaration.partition(":")
        if separator and key.strip().lower() == "stroke-dasharray":
            return value.strip()
    return None


def _polyline(element: ET.Element) -> list[tuple[float, float]]:
    """Sample supported editable paths without changing their scientific endpoints."""
    kind = element.tag.rsplit("}", 1)[-1]
    if kind == "line":
        return [(float(element.get("x1", "0")), float(element.get("y1", "0"))), (float(element.get("x2", "0")), float(element.get("y2", "0")))]
    if kind in {"polyline", "polygon"}:
        tokens = re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?", element.get("points", ""))
        if len(tokens) < 4 or len(tokens) % 2:
            raise ValueError("Invalid polygon coordinates")
        points = [(float(tokens[index]), float(tokens[index + 1])) for index in range(0, len(tokens), 2)]
        if kind == "polygon" and points:
            points.append(points[0])
        return points
    if kind != "path":
        raise ValueError(f"Unsupported dashed shape: {kind}")
    tokens = re.findall(r"[A-Za-z]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?", element.get("d", ""))
    cursor = 0
    command: str | None = None

    def numbers(count: int) -> list[float]:
        nonlocal cursor
        values = tokens[cursor:cursor + count]
        if len(values) != count or any(token.isalpha() for token in values):
            raise ValueError("Incomplete path command")
        cursor += count
        return [float(token) for token in values]

    points: list[tuple[float, float]] = []
    start: tuple[float, float] | None = None
    while cursor < len(tokens):
        if not tokens[cursor].isalpha():
            raise ValueError("Implicit or malformed path coordinate groups are not expanded")
        cursor += 1
        command = tokens[cursor - 1]
        if command == "M":
            if start is not None:
                raise ValueError("Multiple path subpaths are not expanded")
            x, y = numbers(2)
            points = [(x, y)]
            start = (x, y)
        elif command == "L":
            if start is None:
                raise ValueError("Line without an initial move")
            points.append(tuple(numbers(2)))
        elif command in {"C", "Q"}:
            if start is None:
                raise ValueError("Curve without an initial move")
            controls = numbers(6 if command == "C" else 4)
            x0, y0 = points[-1]
            if command == "C":
                x1, y1, x2, y2, x3, y3 = controls
            else:
                x1, y1, x3, y3 = controls
            # Absolute cubic/quadratic paths used by the renderer. Eighty subdivisions
            # keep the usual pathway curves visually faithful while remaining editable.
            for index in range(1, 81):
                t = index / 80
                if command == "C":
                    x = (1-t)**3*x0 + 3*(1-t)**2*t*x1 + 3*(1-t)*t*t*x2 + t**3*x3
                    y = (1-t)**3*y0 + 3*(1-t)**2*t*y1 + 3*(1-t)*t*t*y2 + t**3*y3
                else:
                    x = (1-t)**2*x0 + 2*(1-t)*t*x1 + t*t*x3
                    y = (1-t)**2*y0 + 2*(1-t)*t*y1 + t*t*y3
                points.append((x, y))
        elif command == "Z":
            if start is None:
                raise ValueError("Close path without an initial move")
            points.append(start)
        else:
            # Relative paths, arcs, and unsupported shorthand remain on the normal
            # renderer path. They are reported, never silently converted to false geometry.
            raise ValueError(f"Unsupported dashed path command: {command}")
    if not points or not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("Missing or non-finite path coordinates")
    return points


def _dash_paths(points: list[tuple[float, float]], pattern: list[float]) -> list[str]:
    paths: list[str] = []
    pattern_index = 0
    consumed = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length == 0:
            continue
        passed = 0.0
        while passed < length - 1e-8:
            available = max(0.0, length - passed)
            step = min(available, pattern[pattern_index] - consumed)
            end_x, end_y = x1 + dx * (passed + step) / length, y1 + dy * (passed + step) / length
            if pattern_index % 2 == 0 and step > 0:
                start_x, start_y = x1 + dx * passed / length, y1 + dy * passed / length
                paths.append(f"M {start_x:.3f} {start_y:.3f} L {end_x:.3f} {end_y:.3f}")
            passed += step
            consumed += step
            if consumed >= pattern[pattern_index] - 1e-8:
                consumed = 0.0
                pattern_index = (pattern_index + 1) % len(pattern)
            elif step <= 0:
                raise ValueError("Non-advancing dash geometry")
    if not paths:
        raise ValueError("Degenerate path contains no visible dash")
    return paths


def _explicit_dash_svg(original: bytes) -> tuple[bytes, int, int]:
    """Preserve native SVG; vectorize dash patterns only on the PyMuPDF conversion copy."""
    root = ET.fromstring(original)
    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    qualified = lambda tag: f"{{{namespace}}}{tag}" if namespace else tag
    parents = {child: parent for parent in root.iter() for child in parent}
    plans = []
    failures = []
    for element in list(root.iter()):
        declared = _dash_value(element)
        if not declared or declared.strip() == "none":
            continue
        try:
            pattern = [float(item) for item in re.split(r"[,\s]+", declared.strip()) if item]
            if not pattern or any(not math.isfinite(item) or item <= 0 for item in pattern):
                raise ValueError("Dash lengths must be finite and positive")
            if len(pattern) % 2:
                pattern *= 2
            if "pathLength" in element:
                declared_length = float(element.get("pathLength", "0"))
                natural_length = sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(_polyline(element), _polyline(element)[1:]))
                if declared_length <= 0:
                    raise ValueError("pathLength must be positive")
                pattern = [item * natural_length / declared_length for item in pattern]
            segments = _dash_paths(_polyline(element), pattern)
            plans.append((element, segments, declared))
        except (TypeError, ValueError) as exc:
            failures.append(f"{element.get('id', element.tag)}: {exc}")
    if failures:
        raise ValueError("Unfaithful dash geometry rejected: " + "; ".join(failures))
    segment_count = 0
    for element, segments, declared in plans:
        attrs = dict(element.attrib)
        for key in ("d", "x1", "y1", "x2", "y2", "points", "stroke-dasharray", "pathLength"):
            attrs.pop(key, None)
        if "style" in attrs:
            remaining_style = ";".join(part for part in attrs["style"].split(";")
                                       if part.strip() and part.partition(":")[0].strip().lower() != "stroke-dasharray")
            if remaining_style:
                attrs["style"] = remaining_style
            else:
                attrs.pop("style")
        attrs["data-dash-expanded"] = "true"
        attrs["data-dash-pattern"] = declared
        group = ET.Element(qualified("g"), attrs)
        for index, d in enumerate(segments, start=1):
            child_attrs = dict(attrs)
            child_attrs["id"] = f"{attrs.get('id', 'dash')}-segment-{index}"
            child_attrs["d"] = d
            child_attrs["fill"] = "none"
            ET.SubElement(group, qualified("path"), child_attrs)
        parent = parents[element]
        parent.insert(list(parent).index(element), group)
        parent.remove(element)
        segment_count += len(segments)
    if namespace:
        ET.register_namespace("", namespace)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), len(plans), segment_count


class _UnsupportedPymupdfPaint(ValueError):
    """Paint semantics that must not be silently approximated by the PyMuPDF backend."""


def _local_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _inline_css(element: ET.Element, properties: set[str]) -> dict[str, tuple[int, str, str]]:
    """Read only semicolon-separated inline declarations; never infer stylesheet cascade."""
    declarations: dict[str, tuple[int, str, str]] = {}
    for index, part in enumerate(element.get("style", "").split(";")):
        key, separator, value = part.partition(":")
        normalized = key.strip().lower()
        if not separator or normalized not in properties:
            continue
        if normalized in declarations:
            raise _UnsupportedPymupdfPaint(f"duplicate inline {normalized} on {element.get('id', _local_name(element))}")
        declarations[normalized] = (index, key.strip(), value.strip())
    return declarations


def _plain_nonnegative(element: ET.Element, name: str) -> float | None:
    raw = element.get(name)
    if raw is None:
        return None
    token = raw.strip()
    if not re.fullmatch(r"[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?", token):
        return None
    value = float(token)
    return value if math.isfinite(value) and value >= 0 else None


def _normalized_radius_text(value: float) -> str:
    return "0" if value == 0 else format(value, ".15g")


def _normalize_rect_radius(element: ET.Element) -> int:
    """Normalize only plainly numeric, over-range rect radii on a conversion copy."""
    if _local_name(element) != "rect" or "rx" not in element.attrib and "ry" not in element.attrib:
        return 0
    names = ("width", "height", "rx", "ry")
    values = {name: _plain_nonnegative(element, name) for name in names}
    # A missing radius inherits its sibling; every other missing/unit/invalid value is not calculable.
    if values["width"] is None or values["height"] is None:
        return 0
    if any(element.get(name) is not None and values[name] is None for name in ("rx", "ry")):
        return 0
    if values["rx"] is None:
        values["rx"] = values["ry"]
    if values["ry"] is None:
        values["ry"] = values["rx"]
    if values["rx"] is None or values["ry"] is None:
        return 0
    width, height = values["width"], values["height"]
    assert width is not None and height is not None
    corrected = False
    for name in ("rx", "ry"):
        value = values[name]
        assert value is not None
        effective = min(value, width / 2, height / 2)
        if value > effective:
            element.set(name, _normalized_radius_text(effective))
            corrected = True
    return int(corrected)


def _single_stop_color(gradient: ET.Element, elements: list[ET.Element], reference: str, parent_by_child: dict[ET.Element, ET.Element]) -> str:
    matches = [element for element in elements if element.get("id") == reference]
    if len(matches) != 1:
        raise _UnsupportedPymupdfPaint(f"paint url(#{reference}) has {len(matches)} matching IDs")
    if matches[0] is not gradient or _local_name(gradient) != "linearGradient":
        raise _UnsupportedPymupdfPaint(f"paint url(#{reference}) is not one unique linearGradient")
    stops = [element for element in gradient.iter() if element is not gradient and _local_name(element) == "stop"]
    if len(stops) != 1:
        raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} has {len(stops)} stops, not one")
    stop = stops[0]
    declarations = _inline_css(stop, {"stop-color", "stop-opacity"})
    color = declarations.get("stop-color", (-1, "", stop.get("stop-color", "")))[2]
    if not re.fullmatch(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})", color.strip()):
        raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} has no explicit inline/attribute #RGB/#RRGGBB stop-color")
    opacity = declarations.get("stop-opacity", (-1, "", stop.get("stop-opacity", "1")))[2].strip()
    if not re.fullmatch(r"1(?:\.0+)?", opacity):
        raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} has nonopaque or unsupported stop-opacity={opacity!r}")
    if any(key.rsplit("}", 1)[-1].casefold() == "href" for key in gradient.attrib):
        raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} inherits another definition through href")
    if gradient.get("spreadMethod", "pad").strip().lower() != "pad":
        raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} uses unsupported spread semantics")
    ancestor = gradient
    while ancestor is not None:
        if ancestor.get("stop-opacity") is not None or re.search(r"(?:^|;)\s*stop-opacity\s*:", ancestor.get("style", ""), re.IGNORECASE):
            raise _UnsupportedPymupdfPaint(f"linearGradient #{reference} has an ancestor stop-opacity declaration that this fallback does not resolve")
        ancestor = parent_by_child.get(ancestor)
    return color.strip()


def _pymupdf_svg_preprocess(original: bytes) -> tuple[bytes, int, int]:
    """Return (conversion bytes, flattened paint references, corrected rounded rectangles).

    Only a mathematically solid one-stop linearGradient is flattened. Any other paint URL
    unresolved here fails closed so a different backend can be tried by the caller.
    """
    root = ET.fromstring(original)
    elements = list(root.iter())
    parent_by_child = {child: parent for parent in elements for child in parent}
    candidates: list[tuple[ET.Element, str, str, str]] = []
    stylesheet_has_stop_semantics = False
    paint_properties = {"fill", "stroke"}
    for element in elements:
        if _local_name(element) == "style":
            css = "".join(element.itertext())
            if re.search(r"(?:^|[;{])\s*stop-(?:color|opacity)\s*:", css, re.IGNORECASE):
                stylesheet_has_stop_semantics = True
            if re.search(r"(?:^|[;{])\s*(?:fill|stroke)\s*:[^;}]*url\s*\(", css, re.IGNORECASE):
                raise _UnsupportedPymupdfPaint("stylesheet fill/stroke paint-url requires unsupported CSS cascade")
        declarations = _inline_css(element, paint_properties)
        for name in sorted(paint_properties):
            attribute = element.get(name)
            inline = declarations.get(name)
            attribute_has_url = attribute is not None and re.search(r"url\s*\(", attribute, re.IGNORECASE) is not None
            inline_has_url = inline is not None and re.search(r"url\s*\(", inline[2], re.IGNORECASE) is not None
            if (attribute_has_url or inline_has_url) and attribute is not None and inline is not None:
                raise _UnsupportedPymupdfPaint(f"conflicting attribute/inline {name} paint declarations on {element.get('id', _local_name(element))}")
            if attribute_has_url:
                candidates.append((element, "attribute", name, attribute))
            elif inline_has_url:
                candidates.append((element, "style", name, inline[2]))
        if candidates and stylesheet_has_stop_semantics:
            raise _UnsupportedPymupdfPaint("stylesheet stop-color/stop-opacity declarations prevent safe paint flattening")

    if candidates and stylesheet_has_stop_semantics:
        # CSS may legally follow the paint-server definition or its references.
        raise _UnsupportedPymupdfPaint("stylesheet stop-color/stop-opacity declarations prevent safe paint flattening")

    replacements: dict[tuple[int, str], tuple[ET.Element, str, str, str]] = {}
    flattened_count = 0
    for element, location, name, value in candidates:
        match = re.fullmatch(r"url\(\s*(#[^)\s]+)\s*\)", value.strip(), re.IGNORECASE)
        if not match or not match.group(1).startswith("#") or len(match.group(1)) < 2:
            raise _UnsupportedPymupdfPaint(f"unsupported local paint reference {value!r}")
        reference = match.group(1)[1:]
        matches = [candidate for candidate in elements if candidate.get("id") == reference]
        if len(matches) != 1:
            raise _UnsupportedPymupdfPaint(f"paint url(#{reference}) has {len(matches)} matching IDs")
        color = _single_stop_color(matches[0], elements, reference, parent_by_child)
        replacements[(id(element), name)] = (element, location, name, color)
        flattened_count += 1

    # Fail closed if any paint URL escaped the narrowly supported paths above.
    for element in elements:
        declarations = _inline_css(element, paint_properties)
        for name in paint_properties:
            attribute = element.get(name, "")
            inline = declarations.get(name, (-1, "", ""))[2]
            replacement = replacements.get((id(element), name))
            if replacement is None and (re.search(r"url\s*\(", attribute, re.IGNORECASE) or re.search(r"url\s*\(", inline, re.IGNORECASE)):
                raise _UnsupportedPymupdfPaint(f"unresolved {name} paint-url on {element.get('id', _local_name(element))}")
        for (element_id, name), (_, location, _, color) in replacements.items():
            if element_id != id(element):
                continue
            if location == "attribute":
                element.set(name, color)
            else:
                declaration = _inline_css(element, paint_properties)[name]
                parts = element.get("style", "").split(";")
                parts[declaration[0]] = f" {declaration[1]}: {color}"
                element.set("style", ";".join(parts))

    rounded_count = sum(_normalize_rect_radius(element) for element in elements)
    if not flattened_count and not rounded_count:
        return original, 0, 0
    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    if namespace:
        ET.register_namespace("", namespace)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), flattened_count, rounded_count


def _pdf_from_pymupdf(svg: Path, pdf: Path) -> tuple[bool, str]:
    try:
        import fitz  # type: ignore
        conversion_copy, flattened_count, rounded_count = _pymupdf_svg_preprocess(svg.read_bytes())
        conversion_copy, dashed_path_count, dashed_segment_count = _explicit_dash_svg(conversion_copy)
        document = fitz.open(stream=conversion_copy, filetype="svg")
        payload = document.convert_to_pdf()
        document.close()
        converted = fitz.open("pdf", payload)
        converted.save(str(pdf))
        converted.close()
        detail = "PyMuPDF SVG to PDF"
        detail += f"; equivalent single-stop paint references flattened={flattened_count}"
        detail += f"; over-range rounded rectangles normalized={rounded_count}"
        if dashed_path_count:
            detail += f"; faithfully expanded {dashed_path_count} dashed paths into {dashed_segment_count} vector segments"
        return pdf.is_file() and pdf.stat().st_size > 500, detail
    except ImportError:
        return False, "PyMuPDF unavailable"
    except _UnsupportedPymupdfPaint as exc:
        return False, f"unsupported PyMuPDF paint semantics: {exc}"
    except Exception as exc:
        return False, f"PyMuPDF conversion failed: {exc}"


def _png_from_pymupdf(pdf: Path, png: Path, dpi: int = 200) -> tuple[bool, str]:
    try:
        import fitz  # type: ignore
        with fitz.open(str(pdf)) as document:
            if len(document) == 0:
                return False, "PDF has no pages"
            page = document[0]
            if len(document) > 1:
                # Export a real preview of the first page; pathway diagrams are single-page outputs.
                pass
            pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
            pixmap.save(str(png))
        return png.is_file(), f"PyMuPDF PDF rasterization at {dpi} dpi"
    except ImportError:
        return False, "PyMuPDF unavailable"
    except Exception as exc:
        return False, f"PyMuPDF rasterization failed: {exc}"


def _png_details(png: Path) -> tuple[bool, str]:
    if not png.is_file():
        return False, "PNG was not produced."
    size = png.stat().st_size
    try:
        raw = png.read_bytes()[:33]
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            return False, "Output does not have a PNG signature."
        width, height = struct.unpack(">II", raw[16:24])
    except (OSError, struct.error) as exc:
        return False, f"Cannot inspect PNG: {exc}"
    if size < 1024 or width < 20 or height < 20:
        return False, f"PNG too small or blank candidate: {size} bytes, {width}x{height}."
    try:
        from PIL import Image, ImageStat  # type: ignore
        with Image.open(png) as image:
            image.verify()
        with Image.open(png) as image:
            sample = image.convert("RGB")
            sample.thumbnail((300, 300))
            colors = sample.getcolors(maxcolors=1000000)
            extrema = ImageStat.Stat(sample).extrema
        if colors is not None and len(colors) < 2:
            return False, f"PNG is monochrome/blank: {width}x{height}, {size} bytes."
        if all(low == high for low, high in extrema):
            return False, f"PNG has constant pixel values: {width}x{height}."
        return True, f"Real nonblank PNG: {width}x{height}, {size} bytes, {len(colors) if colors is not None else '>1000000'} sampled colors."
    except ImportError:
        return size >= 1024, f"PNG signature and size valid ({width}x{height}, {size} bytes); Pillow unavailable for pixel-level blank check."


def export_figure(svg: Path, out_dir: Path, width: float, height: float) -> tuple[list[str], list[dict[str, Any]], dict[str, Any]]:
    pdf = out_dir / "figure.pdf"
    png = out_dir / "figure.png"
    exports: list[str] = []
    checks: list[dict[str, Any]] = []
    provenance: dict[str, Any] = {"svg": svg.name, "pdf_renderer": None, "png_renderer": None, "requested_pixel_size": [round(width * 2), round(height * 2)], "dpi": 200, "attempts": []}
    pdf_ok = False
    png_ok = False
    try:
        import cairosvg  # type: ignore
        try:
            cairosvg.svg2pdf(url=str(svg), write_to=str(pdf))
            pdf_ok = pdf.is_file() and pdf.stat().st_size > 500
            provenance["attempts"].append({"renderer": "cairosvg", "target": "pdf", "ok": pdf_ok})
            if pdf_ok:
                provenance["pdf_renderer"] = "cairosvg"
            cairosvg.svg2png(url=str(svg), write_to=str(png), scale=2.0)
            png_ok, detail = _png_details(png)
            provenance["attempts"].append({"renderer": "cairosvg", "target": "png", "ok": png_ok, "detail": detail})
            if png_ok:
                provenance["png_renderer"] = "cairosvg scale=2"
        except Exception as exc:
            provenance["attempts"].append({"renderer": "cairosvg", "ok": False, "detail": str(exc)})
    except ImportError:
        provenance["attempts"].append({"renderer": "cairosvg", "ok": False, "detail": "module unavailable"})
    rsvg = shutil.which("rsvg-convert")
    if rsvg and not pdf_ok:
        ok, detail = _run([rsvg, "-f", "pdf", "-o", str(pdf), str(svg)])
        pdf_ok = ok and pdf.is_file() and pdf.stat().st_size > 500
        provenance["attempts"].append({"renderer": "rsvg-convert", "target": "pdf", "ok": pdf_ok, "detail": detail})
        if pdf_ok:
            provenance["pdf_renderer"] = "rsvg-convert"
    if rsvg and not png_ok:
        ok, detail = _run([rsvg, "-f", "png", "-w", str(round(width * 2)), "-o", str(png), str(svg)])
        png_ok = ok and _png_details(png)[0]
        provenance["attempts"].append({"renderer": "rsvg-convert", "target": "png", "ok": png_ok, "detail": detail})
        if png_ok:
            provenance["png_renderer"] = "rsvg-convert 2x"
    office = shutil.which("libreoffice") or shutil.which("soffice")
    if office and not pdf_ok:
        ok, detail = _run([office, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(svg)], timeout=180, cwd=out_dir)
        pdf_ok = ok and pdf.is_file() and pdf.stat().st_size > 500
        provenance["attempts"].append({"renderer": "libreoffice", "target": "pdf", "ok": pdf_ok, "detail": detail})
        if pdf_ok:
            provenance["pdf_renderer"] = "libreoffice"
    if not pdf_ok:
        ok, detail = _pdf_from_pymupdf(svg, pdf)
        pdf_ok = ok
        provenance["attempts"].append({"renderer": "pymupdf", "target": "pdf", "ok": ok, "detail": detail})
        if ok:
            provenance["pdf_renderer"] = "pymupdf"
    if pdf_ok and not png_ok:
        pdftoppm = shutil.which("pdftoppm")
        if pdftoppm:
            prefix = out_dir / "figure"
            ok, detail = _run([pdftoppm, "-r", "200", "-png", "-singlefile", str(pdf), str(prefix)], timeout=180)
            png_ok = ok and _png_details(png)[0]
            provenance["attempts"].append({"renderer": "pdftoppm", "target": "png", "ok": png_ok, "detail": detail})
            if png_ok:
                provenance["png_renderer"] = "pdftoppm 200dpi"
    if pdf_ok and not png_ok:
        ok, detail = _png_from_pymupdf(pdf, png, 200)
        png_ok = ok and _png_details(png)[0]
        provenance["attempts"].append({"renderer": "pymupdf", "target": "png", "ok": png_ok, "detail": detail})
        if png_ok:
            provenance["png_renderer"] = "pymupdf 200dpi"
    if pdf_ok:
        exports.append(pdf.name)
        checks.append({"check": "real PDF export", "result": "pass", "detail": f"{pdf.name}, {pdf.stat().st_size} bytes, renderer={provenance['pdf_renderer']}"})
    else:
        checks.append({"check": "real PDF export", "result": "fail", "detail": "No renderer produced a valid PDF; editable SVG remains available."})
    valid_png, detail = _png_details(png)
    if valid_png:
        if png.name not in exports:
            exports.append(png.name)
        checks.append({"check": "nonblank rendered preview", "result": "pass", "detail": detail})
    else:
        checks.append({"check": "nonblank rendered preview", "result": "fail", "detail": detail})
    pdffonts = shutil.which("pdffonts")
    if pdf_ok and pdffonts:
        ok, font_detail = _run([pdffonts, str(pdf)], timeout=30)
        checks.append({"check": "PDF font table", "result": "pass" if ok else "fail", "detail": font_detail or "pdffonts returned no font rows."})
    elif pdf_ok:
        checks.append({"check": "PDF font table", "result": "info", "detail": "pdffonts unavailable; font presence in SVG recorded, PDF embedding not independently certified."})
    provenance["exports"] = list(exports)
    return exports, checks, provenance
