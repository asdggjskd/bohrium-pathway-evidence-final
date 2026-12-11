"""Case, source, and provenance I/O using only local runtime files."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


@dataclass
class SourceDoc:
    name: str
    path: str | None
    kind: str
    text: str = ""
    pages: dict[int, str] = field(default_factory=dict)
    sha256: str | None = None
    status: str = "pending"
    method: str = "none"
    bytes: int | None = None
    error: str | None = None
    declared_refs: list[str] = field(default_factory=list)
    _table_records: list[list[str]] | None = field(default=None, repr=False)
    _table_error: str | None = field(default=None, repr=False)

    def record(self) -> dict[str, Any]:
        declared = sorted(set(self.declared_refs or [self.name]))
        return {
            "name": self.name,
            "path": self.path,
            "kind": self.kind,
            "status": self.status,
            "extraction_method": self.method,
            "page_count": len(self.pages) if self.pages else (1 if self.text else 0),
            "bytes": self.bytes,
            "sha256": self.sha256,
            "error": self.error,
            "declared_refs": declared,
        }


def read_json(path: Path) -> tuple[Any, list[str]]:
    notes: list[str] = []
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle), notes
    except FileNotFoundError:
        notes.append(f"Case file not found: {path}")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        notes.append(f"Cannot read valid JSON from {path}: {exc}")
    return None, notes


def case_identifier(case: dict[str, Any]) -> Any:
    for key in ("case_id", "id", "input_id", "example_id"):
        if key in case and case[key] not in (None, ""):
            return case[key]
    return None


def raw_output_contract(case: dict[str, Any]) -> Any:
    for key in ("output_contract", "contract", "contracts", "spec"):
        value = case.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def contract_fields(raw: Any) -> tuple[list[str], set[str], Any]:
    """Return declared field names, required names, and the unmodified contract."""
    if raw is None:
        return [], set(), raw
    current = raw
    required: set[str] = set()
    if isinstance(current, str):
        stripped = current.strip()
        if stripped.startswith(("{", "[")):
            try:
                current = json.loads(stripped)
            except json.JSONDecodeError:
                current = raw
    if isinstance(current, dict):
        if isinstance(current.get("output_contract"), (dict, list, str)):
            return contract_fields(current["output_contract"])
        nested = current.get("fields")
        if isinstance(nested, (dict, list)):
            current = nested
        props = current.get("properties") if isinstance(current, dict) else None
        if isinstance(props, dict):
            names = list(props)
            declared = current.get("required", [])
            required = set(declared) if isinstance(declared, list) else set()
            for name, spec in props.items():
                if isinstance(spec, dict) and spec.get("required") is True:
                    required.add(name)
            return names, required or set(names), raw
        if isinstance(current, dict) and "name" in current and len(current) < 8:
            return [str(current["name"])], {str(current["name"])}, raw
        declared = current.get("required") if isinstance(current, dict) else None
        if isinstance(declared, list) and all(isinstance(item, str) for item in declared):
            required.update(declared)
        names = []
        for key, spec in current.items():
            if key in {"required", "additionalProperties", "description", "title", "version"}:
                continue
            names.append(str(key))
            if isinstance(spec, dict) and spec.get("required") is True:
                required.add(str(key))
        return names, required or set(names), raw
    if isinstance(current, list):
        names = []
        for item in current:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                name = next((item[k] for k in ("name", "key", "field", "id") if k in item), None)
                if name is not None:
                    names.append(str(name))
                    if item.get("required") is True:
                        required.add(str(name))
        return names, required or set(names), raw
    if isinstance(current, str):
        names = [part.strip() for part in re.split(r"[\n,;]+", current) if part.strip()]
        return names, set(names), raw
    return [], set(), raw


def _sha256(path: Path) -> tuple[str | None, int | None]:
    try:
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
                size += len(block)
        return digest.hexdigest(), size
    except OSError:
        return None, None


def _candidate_path(value: str, case_path: Path) -> Path | None:
    if not value or "\n" in value or len(value) > 4096:
        return None
    expanded = os.path.expandvars(os.path.expanduser(value))
    path = Path(expanded)
    candidates = [path] if path.is_absolute() else [case_path.parent / path, Path("/input") / path]
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _walk_source_refs(value: Any, key: str = "") -> Iterable[tuple[str, Any]]:
    source_keys = {"sources", "materials", "files", "artifacts", "attachments", "inputs", "documents", "references"}
    path_keys = {"path", "file", "file_path", "filepath", "source", "source_path", "pdf", "svg", "base_svg"}
    if isinstance(value, dict):
        content = value.get("content", value.get("text"))
        name = value.get("name", value.get("filename", value.get("id")))
        if isinstance(content, str) and name:
            yield str(name), {"content": content, "kind": "virtual"}
        for child_key, child in value.items():
            if child_key in source_keys:
                yield from _walk_source_refs(child, child_key)
            elif child_key in path_keys and isinstance(child, str):
                # Relation endpoint source='A' is a biological ID, not a source filename.
                path_shaped = child_key != "source" or bool(re.search(r"\.[A-Za-z0-9]{1,6}(?:$|[?#])|[/\\]", child))
                if path_shaped:
                    yield child, {"kind": "path"}
            elif isinstance(child, (dict, list)) and child_key not in {"graph", "output_contract", "contract", "contracts"}:
                yield from _walk_source_refs(child, child_key)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_source_refs(item, key)
    elif isinstance(value, str) and key in source_keys:
        yield value, {"kind": "path"}


def _extract_pdf(doc: SourceDoc) -> None:
    path = Path(doc.path or "")
    try:
        import fitz  # type: ignore
        with fitz.open(str(path)) as pdf:
            doc.pages = {index + 1: page.get_text("text") for index, page in enumerate(pdf)}
        doc.text = "\n\f\n".join(doc.pages.values())
        doc.method = "pymupdf"
        doc.status = "read" if doc.text.strip() else "empty"
        if doc.status == "empty":
            doc.error = "PDF text layer is empty; OCR or Agent visual review is required."
        return
    except ImportError:
        pass
    except Exception as exc:
        doc.error = f"PyMuPDF extraction failed: {exc}"
    executable = shutil.which("pdftotext")
    if executable:
        try:
            proc = subprocess.run(
                [executable, "-layout", str(path), "-"], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=120, check=False,
            )
            if proc.returncode == 0:
                chunks = proc.stdout.split("\f")
                if chunks and not chunks[-1].strip():
                    chunks.pop()
                doc.pages = {index + 1: text for index, text in enumerate(chunks)}
                doc.text = proc.stdout
                doc.method = "pdftotext"
                doc.status = "read" if proc.stdout.strip() else "empty"
                if doc.status == "empty":
                    doc.error = "PDF text layer is empty; OCR or Agent visual review is required."
                return
            doc.error = (proc.stderr or f"pdftotext exited {proc.returncode}")[:500]
        except (OSError, subprocess.SubprocessError) as exc:
            doc.error = str(exc)
    else:
        doc.error = doc.error or "No PDF text extractor is available."
    doc.status = "unreadable"


def _declare(doc: SourceDoc, name: Any) -> None:
    declared = str(name)
    if declared and declared not in doc.declared_refs:
        doc.declared_refs.append(declared)


def load_source(name: str, ref: Any, case_path: Path) -> SourceDoc:
    if isinstance(ref, dict) and ref.get("kind") == "virtual":
        text = str(ref.get("content", ""))
        return SourceDoc(
            name=name, path=None, kind="virtual", text=text, pages={1: text},
            status="read", method="case-inline-content", bytes=len(text.encode("utf-8")),
            declared_refs=[name],
        )
    path = _candidate_path(str(name), case_path)
    if path is None:
        return SourceDoc(
            name=name, path=None, kind="missing", status="missing",
            error="Referenced source file was not found relative to the case or /input.",
            declared_refs=[name],
        )
    suffix = path.suffix.lower().lstrip(".") or "text"
    doc = SourceDoc(name=path.name, path=str(path), kind=suffix, declared_refs=[name])
    doc.sha256, doc.bytes = _sha256(path)
    if suffix == "pdf":
        _extract_pdf(doc)
        return doc
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if suffix == "json":
            try:
                parsed = json.loads(text)
                strings: list[str] = []
                def collect(value: Any) -> None:
                    if isinstance(value, str):
                        strings.append(value)
                    elif isinstance(value, dict):
                        for item in value.values():
                            collect(item)
                    elif isinstance(value, list):
                        for item in value:
                            collect(item)
                collect(parsed)
                text = text + "\n" + "\n".join(strings)
                doc.method = "json-raw-and-string-values"
            except json.JSONDecodeError:
                doc.method = "utf8-text"
        else:
            doc.method = "utf8-text"
        doc.text = text
        doc.pages = {1: text} if text else {}
        doc.status = "read" if text.strip() else "empty"
        if not text.strip():
            doc.error = "Source contains no readable text."
    except OSError as exc:
        doc.status = "unreadable"
        doc.error = str(exc)
    return doc


def _normalized_source_ref(value: Any) -> str:
    text = str(value).strip().replace("\\", "/")
    return posixpath.normpath(text) if text else ""


def _basename_only_ref(value: Any) -> bool:
    target = _normalized_source_ref(value)
    return bool(
        target and target not in {".", ".."} and "/" not in target
        and not re.match(r"^[A-Za-z]:", target)
    )


def _basename_candidates(docs: Iterable[SourceDoc], requested: Any, *, readable_only: bool) -> list[SourceDoc]:
    if not _basename_only_ref(requested):
        return []
    target = _normalized_source_ref(requested)
    matches: list[SourceDoc] = []
    for doc in docs:
        if doc.kind in {"missing", "ambiguous"} or doc.status == "missing" or (readable_only and doc.status != "read"):
            continue
        if target in {doc.name, Path(doc.name).stem}:
            matches.append(doc)
    return matches


def resolve_source_docs(docs: list[SourceDoc], requested: Any, *, require_read: bool = False) -> tuple[list[SourceDoc], str | None]:
    """Resolve one declared source identity without positional or ambiguous fallback."""
    if requested in (None, ""):
        candidates = [doc for doc in docs if doc.status == "read"] if require_read else list(docs)
        return candidates, None
    target = _normalized_source_ref(requested)
    exact: list[SourceDoc] = []
    for doc in docs:
        declared = any(_normalized_source_ref(ref) == target for ref in (doc.declared_refs or [doc.name]))
        actual = bool(doc.path and _normalized_source_ref(doc.path) == target)
        if declared or actual:
            exact.append(doc)
    candidates = exact or _basename_candidates(docs, requested, readable_only=False)
    if not candidates:
        return [], f"Cited source not read or not found: {requested}"
    if len(candidates) > 1:
        identities = sorted(doc.path or ref for doc in candidates for ref in (doc.declared_refs or [doc.name]))
        return [], f"Ambiguous source reference {requested!r}; it matches multiple source documents: {identities}"
    doc = candidates[0]
    if doc.kind in {"ambiguous", "missing"}:
        return [], doc.error or f"Source reference could not be resolved: {requested}"
    if require_read and doc.status != "read":
        return [], doc.error or f"Cited source not read or not found: {requested}"
    return [doc], None


def discover_sources(case_path: Path, case: dict[str, Any], extra_refs: Any = None) -> list[SourceDoc]:
    refs: list[tuple[str, Any]] = [(str(case_path), {"kind": "path"})]
    task_value = case.get("task_md")
    if isinstance(task_value, str) and task_value.strip():
        refs.append(("task inline content", {"content": task_value, "kind": "virtual"}))
    task_path = case_path.parent / "task.md"
    if task_path.is_file() and task_path.resolve() != case_path.resolve():
        refs.append((str(task_path), {"kind": "path"}))
    elif Path("/input/task.md").is_file() and case_path != Path("/input/case.json"):
        refs.append(("/input/task.md", {"kind": "path"}))
    refs.extend(_walk_source_refs(case))
    if extra_refs is not None:
        if isinstance(extra_refs, list):
            for item in extra_refs:
                if isinstance(item, dict) and not item.get("content"):
                    identifier = next((item.get(key) for key in ("path", "file", "file_path", "name", "filename", "source") if item.get(key)), None)
                    if identifier:
                        refs.append((str(identifier), {"kind": "path"}))
        refs.extend(_walk_source_refs({"sources": extra_refs}))
    # A conventional runtime input directory can contain undeclared primary artifacts.
    if case_path.parent.name == "input":
        try:
            for child in sorted(case_path.parent.iterdir()):
                if child.is_file() and child.suffix.lower() in {".pdf", ".txt", ".md", ".csv", ".tsv", ".svg"}:
                    refs.append((str(child), {"kind": "path"}))
        except OSError:
            pass

    # Resolve every physical source before interpreting aliases. This makes collision
    # handling independent of whether a basename declaration appears first or last.
    docs: list[SourceDoc] = []
    docs_by_path: dict[str, SourceDoc] = {}
    virtual_refs: list[tuple[str, Any]] = []
    unresolved_refs: list[str] = []
    for name, ref in refs:
        if isinstance(ref, dict) and ref.get("kind") == "virtual":
            virtual_refs.append((str(name), ref))
            continue
        path = _candidate_path(str(name), case_path)
        if path is None:
            unresolved_refs.append(str(name))
            continue
        marker = os.path.normcase(str(path))
        if marker in docs_by_path:
            _declare(docs_by_path[marker], name)
            continue
        doc = load_source(str(name), ref, case_path)
        docs_by_path[marker] = doc
        docs.append(doc)

    seen_virtual: set[tuple[str, str]] = set()
    for name, ref in virtual_refs:
        marker = (name, str(ref.get("content", "")))
        if marker in seen_virtual:
            continue
        seen_virtual.add(marker)
        docs.append(load_source(name, ref, case_path))

    seen_unresolved: set[str] = set()
    for name in unresolved_refs:
        marker = _normalized_source_ref(name)
        if marker in seen_unresolved:
            continue
        seen_unresolved.add(marker)
        # A registered physical/virtual document exists even when its text is empty
        # or unreadable; retain that status instead of manufacturing a missing alias.
        aliases = _basename_candidates(docs, name, readable_only=False)
        if len(aliases) == 1:
            _declare(aliases[0], name)
            continue
        if len(aliases) > 1:
            identities = sorted(doc.path or doc.name for doc in aliases)
            docs.append(SourceDoc(
                name=name, path=None, kind="ambiguous", status="unreadable",
                error=f"Ambiguous source reference {name!r}; basename/stem candidates are {identities}. Use an explicit declared or actual path.",
                declared_refs=[name],
            ))
            continue
        docs.append(load_source(name, {"kind": "path"}, case_path))
    return docs


def normalized_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _table_kind(doc: SourceDoc) -> str | None:
    if doc.kind in {"csv", "tsv"}:
        return doc.kind
    if doc.kind == "virtual":
        suffix = Path(doc.name).suffix.lower().lstrip(".")
        if suffix in {"csv", "tsv"}:
            return suffix
    return None


def _table_records(doc: SourceDoc, delimiter: str) -> tuple[list[list[str]] | None, str | None]:
    if doc._table_records is None and doc._table_error is None:
        try:
            doc._table_records = list(csv.reader(io.StringIO(doc.text, newline=""), delimiter=delimiter, strict=True))
        except (csv.Error, UnicodeError) as exc:
            doc._table_error = f"Cannot parse structured {doc.kind.upper()} source {doc.name}: {exc}"
    return doc._table_records, doc._table_error


def _find_table_quote(doc: SourceDoc, evidence: dict[str, Any], quote: str, page: Any) -> tuple[bool, str]:
    kind = _table_kind(doc)
    if kind is None:
        return False, "Internal table locator dispatch error."
    if page not in (None, ""):
        try:
            page_number = int(page)
        except (TypeError, ValueError):
            return False, f"Non-integer page locator: {page}"
        if page_number not in doc.pages:
            return False, f"Page {page_number} does not exist in {doc.name}; structured locators cannot fall back to full-text search."
    records, parse_error = _table_records(doc, "\t" if kind == "tsv" else ",")
    if parse_error or records is None:
        return False, parse_error or f"Cannot parse structured source {doc.name}."
    if not records:
        return False, f"Structured source {doc.name} has no logical records; the first record must be the header."

    row = evidence.get("row")
    selected_index: int | None = None
    if row not in (None, ""):
        if isinstance(row, int) and not isinstance(row, bool):
            if row < 1 or row > len(records):
                return False, f"Logical record row {row} is outside 1..{len(records)} in {doc.name}; header is row 1."
            selected_index = row - 1
        elif isinstance(row, str):
            matching = [index for index, record in enumerate(records) if record and record[0] == row]
            if len(matching) != 1:
                reason = "is ambiguous" if matching else "was not found"
                return False, f"String row identifier {row!r} {reason} in the first column of {doc.name} ({len(matching)} matches)."
            selected_index = matching[0]
        else:
            return False, f"Row must be a positive integer logical record index or a string first-column identifier: {row!r}"

    field = evidence.get("field")
    field_indexes: list[int] = []
    if field not in (None, ""):
        header = records[0]
        field_indexes = [index for index, name in enumerate(header) if name == str(field)]
        if len(field_indexes) != 1:
            reason = "is ambiguous" if field_indexes else "was not found"
            return False, f"Field {field!r} {reason} in the header of {doc.name} ({len(field_indexes)} exact matches)."

    cells: list[str] = []
    if selected_index is not None and field_indexes:
        record = records[selected_index]
        column = field_indexes[0]
        if column >= len(record):
            return False, f"Field {field!r} has no cell in logical record {selected_index + 1} of {doc.name}."
        cells = [record[column]]
    elif selected_index is not None:
        # Each cell is independent: never manufacture a quote by joining columns.
        cells = list(records[selected_index])
    elif field_indexes:
        column = field_indexes[0]
        cells = [record[column] for record in records if column < len(record)]

    for cell in cells:
        if quote in normalized_text(cell):
            locator = []
            if selected_index is not None:
                locator.append(f"logical record {selected_index + 1}")
            if field not in (None, ""):
                locator.append(f"field {field!r}")
            suffix = ", " + ", ".join(locator) if locator else ""
            return True, f"Recovered in a single {kind.upper()} cell in {doc.name}{suffix}."
    return False, (
        f"Verbatim quote was not found in the selected {kind.upper()} cell(s) in {doc.name}; "
        "row/field failures never fall back to full-text search."
    )


def find_quote(evidence: dict[str, Any], docs: list[SourceDoc]) -> tuple[bool, str]:
    quote = normalized_text(evidence.get("quote"))
    if not quote:
        return False, "Empty evidence quote."
    requested = evidence.get("source")
    page = evidence.get("page")
    has_structured_selector = any(evidence.get(key) not in (None, "") for key in ("row", "field"))
    if has_structured_selector and requested in (None, ""):
        return False, "A row or field locator requires an explicit source identifier."
    candidates, resolution_error = resolve_source_docs(docs, requested, require_read=True)
    if resolution_error:
        return False, resolution_error
    if requested not in (None, "") and not candidates:
        return False, f"Cited source not read or not found: {requested}"
    for doc in candidates:
        if _table_kind(doc) and has_structured_selector:
            return _find_table_quote(doc, evidence, quote, page)
        if page not in (None, "") and doc.pages:
            try:
                page_number = int(page)
            except (TypeError, ValueError):
                return False, f"Non-integer page locator: {page}"
            haystack = normalized_text(doc.pages.get(page_number, ""))
            if quote in haystack:
                detail = f"Recovered on {doc.name}, page {page_number}."
                if has_structured_selector:
                    detail += " Non-tabular row/field selectors were not interpreted as structured locators and were not structurally validated."
                return True, detail
            continue
        if quote in normalized_text(doc.text):
            detail = f"Recovered in {doc.name}."
            if has_structured_selector:
                detail += " Non-tabular row/field selectors were not interpreted as structured locators and were not structurally validated."
            return True, detail
    detail = "Verbatim quote not found in the cited source/locator (whitespace-normalized)."
    if has_structured_selector and all(_table_kind(doc) is None for doc in candidates):
        detail += " Non-tabular row/field selectors were not interpreted as structured locators and were not structurally validated."
    return False, detail


def collect_evidence(graph: dict[str, Any]) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for item in graph.get("evidence", []) if isinstance(graph.get("evidence"), list) else []:
        if isinstance(item, dict):
            collected.append(dict(item))
    for entity in graph.get("entities", []):
        for item in entity.get("evidence", []) if isinstance(entity, dict) else []:
            record = dict(item)
            record.setdefault("claim", f"entity {entity.get('id')}: {entity.get('name')} ({entity.get('kind')}, {entity.get('compartment')})")
            record.setdefault("element_id", entity.get("id"))
            collected.append(record)
    for index, edge in enumerate(graph.get("edges", [])):
        for item in edge.get("evidence", []) if isinstance(edge, dict) else []:
            record = dict(item)
            record.setdefault("claim", f"edge {edge.get('id', index)}: {edge.get('src')} -[{edge.get('kind')}]-> {edge.get('dst')}")
            record.setdefault("element_id", edge.get("id", f"edge-{index + 1}"))
            collected.append(record)
    for edit in graph.get("edits", []):
        for item in edit.get("evidence", []) if isinstance(edit, dict) else []:
            record = dict(item)
            record.setdefault("claim", f"edit {edit.get('target_id')}: {edit.get('reason')}")
            collected.append(record)
    # Stable de-duplication preserves every distinct locator while avoiding repeated table rows.
    unique: list[dict[str, Any]] = []
    seen = set()
    for item in collected:
        marker = json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)
        if marker not in seen:
            seen.add(marker)
            unique.append(item)
    return unique


def draft_from_case(case: dict[str, Any], template: dict[str, Any]) -> dict[str, Any]:
    embedded = case.get("graph")
    if not isinstance(embedded, dict) and "entities" in case and "edges" in case:
        embedded = case
    if isinstance(embedded, dict):
        draft = json.loads(json.dumps(embedded))
    else:
        draft = {"entities": [], "edges": []}
    draft.setdefault("case_id", case_identifier(case))
    draft.setdefault("title", "Source-bound biological mechanism")
    draft.setdefault("mode", "create")
    draft.setdefault("canvas", dict(template.get("canvas", {})))
    draft.setdefault("zones", json.loads(json.dumps(template.get("zones", []))))
    draft.setdefault("aliases", {})
    draft.setdefault("legend_encoding", {
        "channels": [
            {"visual_channel": "node.shape_and_font", "data_field": "entities[].kind", "encoding": "template entity_shapes"},
            {"visual_channel": "edge.stroke_dash_and_terminal", "data_field": "edges[].kind", "encoding": "template edge_styles"}
        ]
    })
    draft.setdefault("contract_values", {})
    draft.setdefault("uncertainty", [])
    draft.setdefault("change_log", [])
    return draft
