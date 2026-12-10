"""Runtime capability and font discovery with explicit substitutions."""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


MODULES = ["PIL", "fontTools", "cairosvg", "fitz", "matplotlib", "lxml", "yaml"]
COMMANDS = ["libreoffice", "soffice", "pdftoppm", "pdftotext", "pdffonts", "rsvg-convert", "fc-list"]


def _fc_fonts(language: str | None = None) -> list[str]:
    executable = shutil.which("fc-list")
    if not executable:
        return []
    command = [executable]
    if language:
        command.append(f":lang={language}")
    command.append("family")
    command.append("file")
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
        if proc.returncode == 0:
            return [line.strip() for line in proc.stdout.splitlines() if line.strip()][:120]
    except (OSError, subprocess.SubprocessError):
        pass
    return []


def _font_candidates() -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    for line in _fc_fonts():
        if ":" in line:
            path, family = line.split(":", 1)
            family = family.split(":", 1)[0].split(",", 1)[0].strip()
            if path.strip() and family:
                candidates.append((family, path.strip()))
    known = [
        ("Noto Sans CJK SC", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        ("Noto Sans CJK SC", "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf"),
        ("Source Han Sans SC", "/usr/share/fonts/opentype/adobe-source-han-sans/SourceHanSansSC-Regular.otf"),
        ("WenQuanYi Zen Hei", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
        ("DejaVu Sans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ("Liberation Sans", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        ("Arial", "C:/Windows/Fonts/arial.ttf"),
        ("Microsoft YaHei", "C:/Windows/Fonts/msyh.ttc"),
    ]
    candidates.extend(known)
    return candidates


def select_font(preferred: list[str] | None = None) -> dict[str, Any]:
    candidates = _font_candidates()
    requested = preferred or ["Noto Sans CJK SC", "Source Han Sans SC", "Arial", "DejaVu Sans"]
    available: list[tuple[str, str]] = []
    for family, raw_path in candidates:
        path = Path(raw_path)
        try:
            if path.is_file():
                available.append((family, str(path)))
        except OSError:
            continue
    # fc-list paths can contain style metadata; retain only plausible existing files.
    for family in requested:
        for candidate_family, path in available:
            if family.casefold() in candidate_family.casefold() or candidate_family.casefold() in family.casefold():
                return {
                    "requested": requested,
                    "family": candidate_family,
                    "path": path,
                    "substituted": candidate_family.casefold() != family.casefold(),
                    "supports_cjk": any(token in candidate_family.casefold() for token in ("cjk", "han", "hei", "yahei", "wenquanyi")),
                }
    if available:
        family, path = available[0]
        return {"requested": requested, "family": family, "path": path, "substituted": True, "supports_cjk": False}
    return {
        "requested": requested,
        "family": "DejaVu Sans",
        "path": None,
        "substituted": True,
        "supports_cjk": False,
        "warning": "No font file discovered; SVG uses generic fallback and non-Latin glyph coverage is unverified.",
    }


def measure_text(text: str, size: float = 22.0, font_path: str | None = None) -> float:
    if font_path:
        try:
            from PIL import ImageFont  # type: ignore
            font = ImageFont.truetype(font_path, max(6, round(size)))
            return float(font.getlength(text))
        except Exception:
            pass
    units = 0.0
    import unicodedata
    for char in text:
        units += 1.0 if unicodedata.east_asian_width(char) in {"W", "F"} else 0.56
    return units * size


def probe_environment() -> dict[str, Any]:
    modules = {name: importlib.util.find_spec(name) is not None for name in MODULES}
    commands = {name: shutil.which(name) for name in COMMANDS}
    fonts = _fc_fonts()
    cjk_fonts = _fc_fonts("zh")
    selected = select_font()
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "executable": sys.executable,
        "modules": modules,
        "commands": commands,
        "fonts": fonts,
        "cjk_fonts": cjk_fonts,
        "selected_font": selected,
        "network_used": False,
        "notes": [
            "Probe records local capabilities only; it does not claim an export succeeded.",
            "Renderer availability and font coverage are checked again for each artifact.",
        ],
    }
