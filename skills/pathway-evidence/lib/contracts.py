"""Preserve per-field output contracts and validate declared artifact paths."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any


ENVELOPE_TYPES = {
    "artifact": "object",
    "evidence": "array",
    "parse": "object",
    "sources": "array",
    "verification": "array",
}
REFERENCE_FIELDS = {"base_svg", "case_path", "input_path", "original_svg"}
SIDECARS = {
    "entities": "entities.json",
    "edges": "edges.json",
    "evidence": "evidence.json",
    "legend": "legend_encoding.json",
    "graph": "graph.json",
    "sources": "sources.json",
    "source_index": "source_index.json",
    "aliases": "aliases.json",
    "verification": "verification.json",
    "change_log": "change_log.json",
    "layout": "layout.json",
    "export_report": "export_report.json",
    "edit_manifest": "edit_manifest.json",
}
# graph.aliases holds biological entity synonyms, not the runtime file-alias manifest.
BIOLOGICAL_ALIAS_BASES = {
    "aliases", "entityaliases", "biologicalaliases", "aliasmap", "aliasesmap",
    "aliasmapping", "aliasesmapping", "entityaliasmap", "entityaliasesmap",
    "entityaliasmapping", "entityaliasesmapping",
}
BIOLOGICAL_ALIAS_KEYS = BIOLOGICAL_ALIAS_BASES


def norm_key(key: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).casefold())


def field_spec(raw: Any, key: str) -> Any:
    """Recover the same field specification that contract_fields enumerates."""
    current = raw
    if isinstance(current, str):
        stripped = current.strip()
        if stripped.startswith(("{", "[")):
            try:
                current = json.loads(stripped)
            except json.JSONDecodeError:
                return None
    if isinstance(current, dict):
        nested = current.get("output_contract")
        if isinstance(nested, (dict, list, str)):
            return field_spec(nested, key)
        nested = current.get("fields")
        if isinstance(nested, (dict, list)):
            return field_spec(nested, key)
        props = current.get("properties")
        if isinstance(props, dict) and key in props:
            return props[key]
        if key in current:
            return current[key]
        if current.get("name") == key:
            return current
    if isinstance(current, list):
        for item in current:
            if isinstance(item, dict) and key in {str(item.get(name)) for name in ("name", "key", "field", "id") if name in item}:
                return item
    return None


def _spec_text(spec: Any) -> str:
    if isinstance(spec, str):
        return spec
    if isinstance(spec, dict):
        values = [spec.get(key) for key in ("title", "description", "format")]
        return " ".join(value for value in values if isinstance(value, str))
    return ""


def _explicit_name(spec: Any) -> tuple[str | None, str]:
    if not isinstance(spec, dict):
        return None, "not_a_field_object"
    if str(spec.get("type", "")).casefold() in {"array", "object", "list", "dict", "set"}:
        for key in ("path", "file", "filename"):
            if key in spec:
                return None, "container_type_conflicts_with_path"
    for key in ("filename", "file_name", "path", "file"):
        if key not in spec:
            continue
        value = spec[key]
        if value is True:
            return None, "path_marker_without_literal_name"
        if isinstance(value, str):
            return value, key
        if value not in (None, False):
            return None, "non_string_filename"
    return None, "no_explicit_name"


def _negated_file_description(spec: Any) -> bool:
    text = _spec_text(spec)
    return bool(re.search(r"\b(?:not|no|without)\s+(?:an?\s+)?(?:file\s+)?(?:file\s+path|filepath|filename|path)\b", text, flags=re.I)) or ("非文件路径" in text)


def _declared_types(spec: Any) -> set[str]:
    if not isinstance(spec, dict):
        return set()
    declared = spec.get("type")
    if isinstance(declared, str):
        return {declared.casefold()}
    if isinstance(declared, list):
        return {str(item).casefold() for item in declared}
    return set()


def _collection_spec(spec: Any) -> bool:
    if isinstance(spec, dict):
        if _declared_types(spec) & {"array", "object", "list", "dict", "set"}:
            return True
        items = spec.get("items")
        if isinstance(items, dict):
            return True
    text = _spec_text(spec)
    return bool(re.search(r"\b(?:array|collection|list\s+of|mapping\s+object)\b", text, flags=re.I))


def incompatible_scalar_path_spec(spec: Any) -> str | None:
    types = _declared_types(spec)
    allowed = {"string", "path", "filepath", "file", "filename", "uri", "uri-reference", "null", "none"}
    if types and not (types & allowed):
        return "declared type=" + ",".join(sorted(types))
    return None


def _key_path_intent(key: str) -> bool:
    norm = norm_key(key)
    if any(token in norm for token in ("contents", "base64", "text_content", "filedata")):
        return False
    return bool(norm.endswith(("path", "filepath", "file", "filename")))


def path_intent(key: str, spec: Any) -> bool:
    name, marker = _explicit_name(spec)
    if name is not None or marker == "path_marker_without_literal_name":
        return True
    if _negated_file_description(spec):
        return False
    if marker in {"container_type_conflicts_with_path", "non_string_filename"}:
        return True
    if bool(_declared_types(spec) & {"array", "object", "list", "dict", "set"}) and marker not in {"container_type_conflicts_with_path", "non_string_filename"}:
        return False
    if isinstance(spec, dict):
        if any(spec.get(key) is True for key in ("path", "file", "filename")):
            return True
        fmt = str(spec.get("format", "")).casefold()
        if fmt in {"path", "filepath", "file-path", "filename"}:
            return True
        # A numeric/boolean type is not converted to a file path by loosely matching
        # prose. Explicit structured path declarations above instead become conflicts.
        if _declared_types(spec) & {"number", "integer", "boolean", "bool", "null"}:
            return False
    if _collection_spec(spec):
        return False
    if re.search(r"(?:\bpath|\bfile|\bfilename)\b|路径|文件", _spec_text(spec), flags=re.I):
        return True
    return _key_path_intent(key)


def is_reference_path(key: str, spec: Any) -> bool:
    norm = norm_key(key)
    if norm in REFERENCE_FIELDS:
        return True
    text = _spec_text(spec)
    return ("input" in norm or "original" in norm) and bool(re.search(r"\b(?:input|provided|origin(?:al)?|given)\b", text, flags=re.I))


def _base_key(key: str) -> str:
    norm = norm_key(key)
    for _ in range(4):
        for suffix in ("filename", "filepath", "path", "file", "json", "svg", "pdf", "png"):
            if norm.endswith(suffix) and len(norm) > len(suffix):
                norm = norm[:-len(suffix)]
                break
        else:
            break
    return norm


def requested_role(key: str, spec: Any, explicit_name: str | None = None) -> str | None:
    base = _base_key(key)
    norm = norm_key(key)
    # A file suffix can identify a conventional artifact; a plural collection name alone cannot.
    extension = ""
    if explicit_name:
        try:
            extension = Path(explicit_name.split("?", 1)[0]).suffix.casefold()
        except (TypeError, ValueError):
            extension = ""
    if extension not in {".svg", ".pdf", ".png", ".json"} and isinstance(spec, dict):
        fmt = str(spec.get("format", "")).casefold()
        extension = f".{fmt}" if fmt in {"svg", "pdf", "png", "json"} else ""
    if extension in {".svg", ".pdf", ".png"} and norm not in ENVELOPE_TYPES:
        return extension[1:]
    svg_aliases = {
        "svg", "editable", "editablesvg", "editablesource", "diagram", "diagramsource",
        "figure", "figuresvg", "mechanism", "mechanismdiagram", "outputsvg", "finalsvg",
    }
    if base in svg_aliases:
        return "svg"
    if base == "source" and re.search(r"\beditable\s+(?:\w+\s+){0,2}(?:source|svg|diagram|figure)\b", _spec_text(spec), flags=re.I):
        return "svg"
    if norm in {"pdf", "pdfpreview"} or base in {"pdf", "pdfpreview", "figurepdf", "pdfdocument", "outputpdf"}:
        return "pdf"
    if norm in {"png", "pngpreview", "preview", "renderpreview"} or base in {"png", "pngpreview", "preview", "renderpreview", "renderedpng", "figurepng"}:
        return "png"
    if base in {"entities", "entitylist", "node", "nodelist"} or base.startswith("entitytable"):
        return "entities"
    if base in {"edges", "edgelist", "relation", "relationlist", "interactions", "interactionlist"} or base.startswith("edgetable"):
        return "edges"
    if base in {"evidence", "claims", "claimlist", "claimrecords"}:
        return "evidence"
    if base in {"verification", "verificationreport", "validation", "checks", "qualitychecks", "exportchecks"}:
        return "verification"
    if base in {"sources", "sourcefiles", "sourceinventory", "sourcefilesinventory", "sourceindex", "sourceversions", "sourceversioninventory"}:
        return "source_index" if base == "sourceindex" else "sources"
    if base in {"legend", "legendencoding", "encoding"}:
        return "legend"
    if base in {"graph", "graphfile", "graphdata"}:
        return "graph"
    if base in BIOLOGICAL_ALIAS_BASES or base == "aliasrecord":
        return "aliases"
    if base in {"changelog", "history", "editrecord", "modificationrecord"}:
        return "change_log"
    if base in {"layout", "layoutdata", "layoutgeometry"}:
        return "layout"
    if base in {"exportreport", "exportprovenance", "exportmetadata"}:
        return "export_report"
    if base in {"editmanifest", "editingmanifest", "editrecords"}:
        return "edit_manifest"
    if base in {"result", "resultjson", "resultdata"}:
        return "result"
    if base in {"provenance", "provenancerecord", "provenancemetadata"}:
        return "provenance"
    return None


def biological_alias_value(key: str, spec: Any, graph: dict[str, Any]) -> Any:
    """Return the supplied entity-alias mapping only for compatible non-file semantics."""
    if norm_key(key) not in BIOLOGICAL_ALIAS_KEYS:
        return NotImplemented
    types = _declared_types(spec)
    object_types = {"object", "dict", "map", "mapping"}
    incompatible_types = {"array", "list", "set", "tuple", "string", "number", "integer", "boolean", "bool"}
    object_declared = bool(types & object_types)
    dictionary_text = bool(re.search(r"\b(?:map|mapping|dictionary|dict|object)\b", _spec_text(spec), flags=re.I))
    if (types & incompatible_types and not object_declared) or (_collection_spec(spec) and not object_declared and not dictionary_text):
        return {"missing_information": {"field": key, "reason": "The biological aliases are a mapping and will not be coerced to the declared array, scalar, or other unspecified collection representation."}}
    aliases = graph.get("aliases", {})
    if not isinstance(aliases, dict):
        return {"missing_information": {"field": key, "reason": "graph.aliases must be an object mapping biological entity identifiers/names to supplied aliases; a non-mapping value was not substituted."}}
    return copy.deepcopy(aliases)


def role_default_name(context: dict[str, Any], role: str | None) -> str | None:
    if role == "result":
        return "result.json"
    if role in SIDECARS:
        return SIDECARS[role]
    artifact = context.get("artifact") if isinstance(context.get("artifact"), dict) else {}
    if role == "svg":
        return artifact.get("editable_source")
    if role == "png":
        return artifact.get("preview")
    if role == "pdf":
        return "figure.pdf" if "figure.pdf" in (artifact.get("exports") or []) else None
    return None


def resolve_generated_path(key: str, spec: Any, context: dict[str, Any], out_dir: Path) -> tuple[str | None, str | None, str | None]:
    """Return the artifact filename and its role, without asserting it has already been written."""
    if not path_intent(key, spec) or is_reference_path(key, spec):
        return None, None, None
    if incompatible_scalar_path_spec(spec):
        return None, "schema_conflict", None
    if key in ENVELOPE_TYPES:
        role = requested_role(key, spec, (context.get("requested_file_names") or {}).get(key))
        return None, role, None
    requested = (context.get("requested_file_names") or {}).get(key)
    if requested:
        role = requested_role(key, spec, requested)
        return requested, role, None
    role = requested_role(key, spec)
    if role == "provenance":
        return None, role, None
    return role_default_name(context, role), role, None


def _inside_output(path: Path, out_dir: Path) -> bool:
    try:
        path.relative_to(out_dir)
        return True
    except ValueError:
        return False


def requested_aliases(raw_contract: Any, out_dir: Path, context: dict[str, Any]) -> dict[str, Any]:
    """Plan validated copies of existing artifacts under explicit structured names."""
    from caseio import contract_fields
    names, _, _ = contract_fields(raw_contract)
    root = out_dir.resolve()
    overrides: dict[str, str] = {}
    requests: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    target_roles: dict[str, dict[str, Any]] = {}
    for key in names:
        spec = field_spec(raw_contract, key)
        if is_reference_path(key, spec):
            continue
        explicit, marker = _explicit_name(spec)
        if not path_intent(key, spec):
            continue
        if explicit is None:
            if marker in {"container_type_conflicts_with_path", "non_string_filename"}:
                errors.append({"field": key, "reason": "The structured path/filename descriptor is incompatible with the declared container or non-string value."})
            continue
        if incompatible_scalar_path_spec(spec):
            errors.append({"field": key, "reason": "The declared scalar type is incompatible with a file-path string; no path was silently reinterpreted."})
            continue
        role = requested_role(key, spec, explicit)
        source = role_default_name(context, role)
        if not isinstance(explicit, str) or not explicit.strip():
            errors.append({"field": key, "reason": "The explicit filename is blank or not a string."})
            continue
        if "\x00" in explicit or "\n" in explicit or "\r" in explicit:
            errors.append({"field": key, "reason": "The explicit output filename contains a forbidden control character."})
            continue
        candidate = Path(explicit).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            candidate = candidate.resolve()
        except OSError as exc:
            errors.append({"field": key, "reason": f"Cannot resolve the explicit output filename: {exc}"})
            continue
        if not _inside_output(candidate, root):
            errors.append({"field": key, "reason": "Explicit output paths must resolve inside the actual output directory; no outside file was written."})
            continue
        graph = context.get("graph") if isinstance(context.get("graph"), dict) else {}
        provided_values = graph.get("contract_values") if isinstance(graph.get("contract_values"), dict) else {}
        provided = provided_values.get(key)
        if isinstance(provided, str) and provided.strip():
            provided_path = Path(provided).expanduser()
            if not provided_path.is_absolute():
                provided_path = root / provided_path
            try:
                provided_path = provided_path.resolve()
            except OSError:
                provided_path = None
            if provided_path == candidate and candidate.is_file() and candidate.stat().st_size > 0:
                # An Agent-provided artifact can carry semantics this deterministic mapper
                # cannot infer. It is accepted only at the exact requested, nonempty location.
                overrides[key] = explicit
                continue
        if role is None or key in ENVELOPE_TYPES:
            errors.append({"field": key, "reason": "The explicit filename cannot be safely resolved to one generated artifact or this is a canonical envelope conflict; no content was copied."})
            continue
        if role == "provenance":
            errors.append({"field": key, "reason": "No single existing artifact establishes the requested generic provenance semantics; one was not invented."})
            continue
        # result.json aliases follow the same byte-copy flow; result metadata contains
        # only source/target names, while hashes stay in the non-copied alias manifest.
        expected_suffix = ".json" if role in SIDECARS or role == "result" else f".{role}"
        if candidate.suffix.casefold() != expected_suffix:
            errors.append({"field": key, "reason": f"Requested {candidate.suffix or '(no suffix)'} does not match the resolved {role} artifact {expected_suffix}."})
            continue
        if source is None:
            errors.append({"field": key, "reason": f"No successful {role} artifact exists to copy to the explicit filename; a filename alone is not reported as a deliverable."})
            continue
        generated_names = set(SIDECARS.values()) | {"figure.svg", "figure.pdf", "figure.png", "result.json", "probe.json", "brief.json", "graph.draft.json", "artifact_aliases.json"}
        if candidate.parent == root and candidate.name.casefold() in {name.casefold() for name in generated_names} and source.casefold() != candidate.name.casefold():
            errors.append({"field": key, "reason": f"The requested name {candidate.name!r} is reserved for a canonical artifact; a different artifact type was not copied over it."})
            continue
        display = explicit
        overrides[key] = display
        entry = {"field": key, "role": role, "source": source, "target_path": candidate, "value": display}
        target_key = str(candidate).casefold()
        previous = target_roles.get(target_key)
        if previous and previous["source"] != source:
            errors.append({"field": key, "reason": f"The explicit output name collides with a different {previous['role']} artifact; it was not overwritten."})
            continue
        target_roles[target_key] = entry
        requests.append(entry)
    return {"overrides": overrides, "requests": requests, "errors": errors}


def _sha256(path: Path) -> tuple[str | None, int | None]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
                size += len(block)
        return digest.hexdigest(), size
    except OSError:
        return None, None


def realize_aliases(plan: dict[str, Any], out_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Copy only verified, nonempty bytes, and compare the resulting artifact hashes."""
    records: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    for reason in plan.get("errors", []):
        checks.append({"check": f"explicit output filename: {reason['field']}", "result": "fail", "detail": reason["reason"]})
    for item in plan.get("requests", []):
        source_path = out_dir / item["source"]
        target: Path = item["target_path"]
        source_hash, source_bytes = _sha256(source_path)
        check_name = f"explicit output filename: {item['field']}"
        if not source_path.is_file() or not source_bytes:
            checks.append({"check": check_name, "result": "fail", "detail": f"Source artifact {item['source']} is absent or empty; requested target {item['value']!r} was not claimed."})
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + f".contract-copy-{os.getpid()}.tmp")
            temporary.write_bytes(source_path.read_bytes())
            target_hash, target_bytes = _sha256(temporary)
            if target_hash != source_hash or target_bytes != source_bytes:
                raise OSError("Copied byte hash/size differs from the source artifact.")
            os.replace(temporary, target)
        except OSError as exc:
            checks.append({"check": check_name, "result": "fail", "detail": f"Could not write {item['value']!r}: {exc}"})
            continue
        records.append({"field": item["field"], "role": item["role"], "source": item["source"], "path": item["value"], "bytes": target_bytes, "sha256": target_hash})
        checks.append({"check": check_name, "result": "pass", "detail": f"Verified nonempty {item['role']} artifact copied to {item['value']}; source and copied-byte SHA-256 match."})
    return records, checks


def verify_declared_paths(raw_contract: Any, result: dict[str, Any], out_dir: Path) -> list[dict[str, Any]]:
    """Do not let explicit or auto-mapped paths point to missing/empty artifacts."""
    from caseio import contract_fields
    names, required, _ = contract_fields(raw_contract)
    checks: list[dict[str, Any]] = []
    for key in names:
        spec = field_spec(raw_contract, key)
        if not path_intent(key, spec):
            continue
        if key in ENVELOPE_TYPES:
            continue
        value = result.get(key)
        if isinstance(value, dict) and set(value) == {"missing_information"}:
            continue
        if not isinstance(value, str) or not value.strip():
            if key in required:
                checks.append({"check": f"contract file value: {key}", "result": "fail", "detail": f"Expected a nonempty file-path string; received {value!r}."})
            continue
        root = out_dir.resolve()
        type_conflict = incompatible_scalar_path_spec(spec)
        if type_conflict:
            checks.append({"check": f"contract file type: {key}", "result": "fail", "detail": "The requested filesystem path is incompatible with the field's " + type_conflict + "."})
            continue
        declared_name, marker = _explicit_name(spec)
        if declared_name:
            declared = Path(declared_name).expanduser()
            if not declared.is_absolute():
                declared = root / declared
            supplied = Path(value).expanduser()
            if not supplied.is_absolute():
                supplied = root / supplied
            try:
                if declared.resolve() != supplied.resolve():
                    checks.append({"check": f"contract filename: {key}", "result": "fail", "detail": f"Field value {value!r} does not match the explicitly declared output filename {declared_name!r}."})
                    continue
            except OSError as exc:
                checks.append({"check": f"contract filename: {key}", "result": "fail", "detail": f"Cannot compare declared and supplied paths: {exc}"})
                continue
        if "\x00" in value or "\n" in value or "\r" in value:
            checks.append({"check": f"contract file: {key}", "result": "fail", "detail": "The path contains a forbidden control character."})
            continue
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = out_dir / candidate
        try:
            candidate = candidate.resolve()
        except OSError as exc:
            checks.append({"check": f"contract file: {key}", "result": "fail", "detail": f"Cannot resolve {value!r}: {exc}"})
            continue
        if not is_reference_path(key, spec) and not _inside_output(candidate, out_dir.resolve()):
            checks.append({"check": f"contract file: {key}", "result": "fail", "detail": f"Output path {value!r} resolves outside the actual output directory; it was not accepted as an exported artifact."})
            continue
        if not candidate.is_file():
            checks.append({"check": f"contract file: {key}", "result": "fail", "detail": f"Declared path {value!r} does not identify an existing regular file."})
            continue
        size = candidate.stat().st_size
        if size <= 0:
            checks.append({"check": f"contract file: {key}", "result": "fail", "detail": f"Declared file {value!r} is empty."})
            continue
        checks.append({"check": f"contract file: {key}", "result": "pass", "detail": f"Existing, nonempty regular file confirmed at declared path {value!r}."})
    for item in result.get("contract_conflicts", []):
        if isinstance(item, dict) and item.get("field") in required:
            checks.append({"check": f"canonical contract conflict: {item['field']}", "result": "fail", "detail": item.get("reason", "Unsatisfied file-path contract.")})
    return checks


def verify_case_metadata(raw_contract: Any, result: dict[str, Any], case_id: Any, case_version: Any) -> list[dict[str, str]]:
    """Check identity/version contract fields without rewriting inconsistent explicit values."""
    from caseio import contract_fields
    names, _, _ = contract_fields(raw_contract)
    checks: list[dict[str, str]] = []
    for key in names:
        spec = field_spec(raw_contract, key)
        if path_intent(key, spec):
            # File-path outputs are validated by the file-identity and containment checks.
            continue
        norm = norm_key(key)
        if norm in {"caseid", "inputid", "exampleid"}:
            label = "case_id"
            expected = case_id
        elif norm == "caseversion" and case_version is not None:
            label = "case_version"
            expected = case_version
        else:
            continue
        supplied = result.get(key)
        same = type(supplied) is type(expected) and supplied == expected
        expected_repr = repr(expected)[:300]
        supplied_repr = repr(supplied)[:300]
        check = {
            "check": f"contract {label}: {key}",
            "result": "pass" if same else "fail",
            "detail": (
                f"Field {key!r} preserves the source {label} value and JSON type."
                if same else
                f"Field {key!r} must preserve source {label} {expected_repr} with JSON type {type(expected).__name__}; "
                f"received {type(supplied).__name__} value {supplied_repr}. The conflicting explicit value was retained for correction, not silently rewritten."
            ),
        }
        checks.append(check)
    return checks
