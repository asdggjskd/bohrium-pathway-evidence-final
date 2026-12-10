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


def _pdf_from_pymupdf(svg: Path, pdf: Path) -> tuple[bool, str]:
    try:
        import fitz  # type: ignore
        conversion_copy, dashed_path_count, dashed_segment_count = _explicit_dash_svg(svg.read_bytes())
        document = fitz.open(stream=conversion_copy, filetype="svg")
        payload = document.convert_to_pdf()
        document.close()
        converted = fitz.open("pdf", payload)
        converted.save(str(pdf))
        converted.close()
        detail = "PyMuPDF SVG to PDF"
        if dashed_path_count:
            detail += f"; faithfully expanded {dashed_path_count} dashed paths into {dashed_segment_count} vector segments"
        return pdf.is_file() and pdf.stat().st_size > 500, detail
    except ImportError:
        return False, "PyMuPDF unavailable"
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
