"""True SVG/PDF/PNG exports with recorded renderer degradation."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any


def _run(command: list[str], timeout: int = 120, cwd: Path | None = None) -> tuple[bool, str]:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=str(cwd) if cwd else None, check=False)
        detail = (proc.stdout + "\n" + proc.stderr).strip()
        return proc.returncode == 0, detail[-1600:]
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def _pdf_from_pymupdf(svg: Path, pdf: Path) -> tuple[bool, str]:
    try:
        import fitz  # type: ignore
        document = fitz.open(str(svg))
        payload = document.convert_to_pdf()
        document.close()
        converted = fitz.open("pdf", payload)
        converted.save(str(pdf))
        converted.close()
        return pdf.is_file() and pdf.stat().st_size > 500, "PyMuPDF SVG to PDF"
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
