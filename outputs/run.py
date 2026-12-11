#!/usr/bin/env python3
"""One-case entry point for evidence-bound biological pathway diagrams."""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
import copy
import json
import os
import re
import time
import traceback
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent
LIB_DIR = SKILL_DIR / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from caseio import (  # noqa: E402
    case_identifier,
    contract_fields,
    discover_sources,
    draft_from_case,
    raw_output_contract,
    read_json,
    resolve_source_docs,
)
from evidence import build_evidence_table, claim_coverage, verify_evidence  # noqa: E402
from export import export_figure  # noqa: E402
from fonts import probe_environment, select_font  # noqa: E402
from source_edit import apply_svg_edits  # noqa: E402
from svg import effective_encoding, render_svg  # noqa: E402
from verify import combine_status, verification_report, verify_graph, verify_layout, verify_svg  # noqa: E402


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str)
        handle.write("\n")
    os.replace(temporary, path)


def read_text(value: Any) -> str:
    return "" if value is None else str(value)


def missing(field: str, reason: str) -> dict[str, Any]:
    return {"field": field, "reason": reason}


def missing_value(field: str, reason: str) -> dict[str, Any]:
    return {"missing_information": {"field": field, "reason": reason}}


def default_work_dir(out_dir: Path) -> Path:
    candidate = Path("/app/work")
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / f".write-test-{os.getpid()}"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
        return candidate
    except OSError:
        candidate = out_dir / "work"
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate


def load_template() -> dict[str, Any]:
    path = SKILL_DIR / "templates" / "pathway.json"
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def base_result(case_id: Any, raw_contract: Any, notes: list[str], graph: dict[str, Any] | None = None) -> dict[str, Any]:
    graph = graph or {}
    return {
        "case_id": case_id,
        "parse": {"status": "ok" if not notes else "partial", "notes": list(notes)},
        "case_status": "incomplete",
        "status": "incomplete",
        "summary": "Case initialized; scientific graph, evidence, artifacts, and exports have not all been verified.",
        "artifact": {"editable_source": None, "exports": [], "preview": None},
        "evidence": [],
        "verification": [{"check": "initialization", "result": "pass", "detail": "Partial result saved before detailed processing."}],
        "change_log": copy.deepcopy(graph.get("change_log", [])) if isinstance(graph.get("change_log", []), list) else [],
        "missing_information": [],
        "uncertainty": copy.deepcopy(graph.get("uncertainty", [])) if isinstance(graph.get("uncertainty", []), list) else [],
        "sources": [],
        "output_contract": raw_contract,
    }


def _descriptor_indicates_path(spec: Any) -> bool:
    if isinstance(spec, str):
        return bool(re.search(r"\b(path|file|filename)\b|路径|文件", spec, flags=re.I))
    if isinstance(spec, dict):
        return any(key in spec for key in ("path", "file", "filename", "artifact"))
    return False


def auto_contract_value(key: str, spec: Any, context: dict[str, Any]) -> Any:
    norm = re.sub(r"[^a-z0-9]", "", key.casefold())
    artifact = context["artifact"]
    evidence = context["evidence"]
    all_files = [name for name in (artifact.get("editable_source"), *(artifact.get("exports") or [])) if name]
    all_files += ["entities.json", "edges.json", "legend_encoding.json", "sources.json", "verification.json"]
    if norm in {"caseid", "inputid", "exampleid"}:
        return context["case_id"]
    if norm in {"status", "casestatus", "runstatus", "completionstatus"}:
        return context["case_status"]
    if norm in {"uncertainty", "uncertainties", "limitations", "caveats"} or "uncertaint" in norm:
        return context["uncertainty"]
    if norm in {"missinginformation", "missingfields", "blockers"} or "missinginformation" in norm:
        return context["missing_information"]
    if "changelog" in norm or norm in {"changes", "modifications", "modificationrecord", "history", "editrecords"}:
        return context["change_log"]
    if "verification" in norm or "validation" in norm or norm in {"checks", "exportchecks", "qualitychecks"}:
        return context["verification"]
    if "evidence" in norm or "citation" in norm or "provenance" in norm or norm in {"claims", "claimrecords"}:
        return evidence
    if norm in {"sources", "sourceinventory", "sourcefiles", "references", "sourceversions"}:
        return context["sources"]
    if norm in {"editable", "editablesource", "editablesvg", "svg", "svgpath", "sourceartifact", "diagramfile", "diagramsource"} or ("editable" in norm and "source" in norm):
        return artifact.get("editable_source") or missing_value(key, "Editable SVG was not produced.")
    if norm in {"pdf", "pdfpath", "figurepdf", "pdfpreview"}:
        return "figure.pdf" if "figure.pdf" in (artifact.get("exports") or []) else missing_value(key, "PDF export failed; see verification.")
    if "preview" in norm or norm in {"png", "pngpath", "renderedpng", "renderpreview"}:
        return artifact.get("preview") or missing_value(key, "A real rendered PNG preview was not produced.")
    if norm in {"export", "exports", "exportedfiles", "renderedexports", "exportartifacts", "targetexports"} or ("export" in norm and "check" not in norm):
        return artifact.get("exports") or []
    if norm in {"artifact", "artifacts", "outputs", "outputfiles", "deliverables", "mainartifact"}:
        return all_files if norm in {"outputs", "outputfiles", "deliverables"} else artifact
    if "entit" in norm or norm in {"nodes", "nodelist"}:
        return context["graph"].get("entities", [])
    if "legend" in norm or "encoding" in norm:
        return "legend_encoding.json" if _descriptor_indicates_path(spec) else context["graph"].get("legend_encoding", {})
    if "edge" in norm or "relation" in norm or "interaction" in norm:
        return context["graph"].get("edges", [])
    if norm in {"result", "mainresult", "summary", "tasksummary", "message", "finalresponse"}:
        return context["summary"]
    if norm in {"parse", "parsestatus", "inputparse"}:
        return context["parse"]
    return missing_value(key, "No deterministic contract mapping exists; provide this field explicitly in graph.contract_values using the original case materials.")


def apply_output_contract(result: dict[str, Any], raw_contract: Any, graph: dict[str, Any]) -> list[dict[str, Any]]:
    names, required, _ = contract_fields(raw_contract)
    explicit = graph.get("contract_values") if isinstance(graph.get("contract_values"), dict) else {}
    # Direct entity/edge arrays need the graph only in the mapping context, not as a duplicate result root field.
    contract_context = dict(result)
    contract_context["graph"] = graph
    unresolved: list[dict[str, Any]] = []
    for key in names:
        if key in explicit and explicit[key] not in (None, ""):
            value = copy.deepcopy(explicit[key])
        else:
            value = auto_contract_value(key, raw_contract.get(key) if isinstance(raw_contract, dict) else None, contract_context)
        result[key] = value
        if key in required and isinstance(value, dict) and set(value) == {"missing_information"}:
            record = value["missing_information"]
            unresolved.append(missing(str(record.get("field", key)), str(record.get("reason", "Required output field unresolved."))))
    return unresolved


def sync_contract_status(result: dict[str, Any], raw_contract: Any) -> None:
    names, _, _ = contract_fields(raw_contract)
    for key in names:
        norm = re.sub(r"[^a-z0-9]", "", key.casefold())
        if norm in {"status", "casestatus", "runstatus", "completionstatus"}:
            result[key] = result["case_status"]


def resolve_graph_path(args: argparse.Namespace, work_dir: Path, case: dict[str, Any]) -> Path | None:
    if args.graph:
        return Path(args.graph).expanduser().resolve()
    conventional = work_dir / "graph.json"
    if conventional.is_file():
        return conventional
    if isinstance(case.get("graph"), dict) or ("entities" in case and "edges" in case):
        return None
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, help="Path to one case.json")
    parser.add_argument("--out", required=True, help="Case output directory")
    parser.add_argument("--graph", help="Reviewed biological graph JSON; defaults to /app/work/graph.json or case.graph")
    parser.add_argument("--work-dir", help="Intermediate work directory; defaults to /app/work or <out>/work")
    parser.add_argument("--prepare", action="store_true", help="Write source inventory, graph draft, and incomplete result only")
    args = parser.parse_args()
    started = time.monotonic()
    case_path = Path(args.case).expanduser().resolve()
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(args.work_dir).expanduser().resolve() if args.work_dir else default_work_dir(out_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    case, notes = read_json(case_path)
    if not isinstance(case, dict):
        case = {}
        if not notes:
            notes.append("Case JSON root must be an object.")
    case_id = case_identifier(case)
    raw_contract = raw_output_contract(case)
    result = base_result(case_id, raw_contract, notes)
    write_json(out_dir / "result.json", result)
    try:
        probe = probe_environment()
        write_json(out_dir / "probe.json", probe)
        template = load_template()
        draft = draft_from_case(case, template)
        write_json(out_dir / "graph.draft.json", draft)
        brief = {
            "case_id": case_id,
            "case_version": case.get("case_version", case.get("version")),
            "source_case": str(case_path),
            "workorder": case.get("workorder", case.get("work_order", "biological_mechanism_pathway")),
            "canvas": draft.get("canvas"),
            "language": draft.get("language", case.get("language", "source language")),
            "requested_exports": ["figure.svg", "figure.pdf", "figure.png"],
            "output_contract_fields": contract_fields(raw_contract)[0],
            "case": case.get("task", case.get("instruction", "See /input/task.md and actual sources")),
        }
        write_json(out_dir / "brief.json", brief)
        base_missing: list[dict[str, Any]] = []
        if case_id in (None, ""):
            base_missing.append(missing("case_id", "No case_id, id, input_id, or example_id was supplied."))
        if raw_contract is None or not contract_fields(raw_contract)[0]:
            base_missing.append(missing("output_contract", "No usable output_contract/contract/contracts/spec field names were found."))
        if not notes:
            result["parse"]["status"] = "partial" if base_missing else "ok"
        result["missing_information"] = list(base_missing)
        graph_path = resolve_graph_path(args, work_dir, case)
        graph: dict[str, Any] | None = None
        if args.prepare:
            docs = discover_sources(case_path, case, draft.get("sources"))
            source_records = [doc.record() for doc in docs]
            result["sources"] = source_records
            write_json(out_dir / "source_index.json", source_records)
            write_json(out_dir / "sources.json", source_records)
            for doc in docs:
                if doc.status in {"missing", "unreadable"}:
                    result["missing_information"].append(missing(f"source:{doc.name}", doc.error or "Source could not be read."))
            result["summary"] = "Preparation complete. Agent review of graph.draft.json and graph.json is required before scientific completion."
            result["case_status"] = result["status"] = "blocked" if result["missing_information"] else "incomplete"
            apply_output_contract(result, raw_contract, draft)
            sync_contract_status(result, raw_contract)
            write_json(out_dir / "result.json", result)
            return 0
        if graph_path is not None:
            loaded_graph, graph_notes = read_json(graph_path)
            notes.extend(graph_notes)
            if isinstance(loaded_graph, dict):
                graph = loaded_graph
            else:
                base_missing.append(missing("graph", f"No valid reviewed graph object at {graph_path}."))
        elif isinstance(case.get("graph"), dict):
            graph = copy.deepcopy(case["graph"])
        elif "entities" in case and "edges" in case:
            graph = copy.deepcopy(case)
        else:
            base_missing.append(missing("graph", "No reviewed graph.json was supplied and the case has no embedded entities/edges graph."))
        result["parse"] = {"status": "partial" if notes or base_missing else "ok", "notes": notes}
        if graph is None:
            result["case_status"] = result["status"] = "blocked"
            result["missing_information"] = base_missing
            result["summary"] = "Blocked before drawing: required case identity, contract, or biological graph is missing."
            result["verification"] = [{"check": "reviewed graph available", "result": "fail", "detail": "No scientific graph was available; no placeholder figure was emitted."}]
            apply_output_contract(result, raw_contract, draft)
            write_json(out_dir / "result.json", result)
            return 0
        # Merge only technical defaults. Scientific entities, relations, names, and evidence stay source-bound.
        graph = copy.deepcopy(graph)
        graph.setdefault("case_id", case_id)
        graph.setdefault("title", case.get("title", "Source-bound biological mechanism"))
        graph.setdefault("mode", "create")
        graph.setdefault("canvas", copy.deepcopy(template.get("canvas", {})))
        graph.setdefault("zones", copy.deepcopy(template.get("zones", [])))
        graph.setdefault("aliases", {})
        graph.setdefault("legend_encoding", copy.deepcopy(draft.get("legend_encoding", {})))
        graph["legend_encoding"] = effective_encoding(graph, template)
        graph.setdefault("contract_values", {})
        graph.setdefault("uncertainty", [])
        graph.setdefault("change_log", [])
        result = base_result(case_id, raw_contract, notes, graph)
        result["parse"]["status"] = "partial" if notes or base_missing else "ok"
        result["missing_information"] = list(base_missing)
        result["sources"] = []
        result["verification"] = [{"check": "reviewed graph loaded", "result": "pass", "detail": "Graph loaded; scientific checks are recorded separately."}]
        apply_output_contract(result, raw_contract, graph)
        write_json(out_dir / "result.json", result)
        docs = discover_sources(case_path, case, graph.get("sources"))
        supplied_sources = graph.get("sources") if isinstance(graph.get("sources"), list) else []
        metadata_values: dict[int, dict[str, dict[str, Any]]] = {}
        source_checks: list[dict[str, Any]] = []

        def metadata_failure(identifier: Any, detail: str) -> None:
            check_name = f"source metadata identity: {identifier}"
            source_checks.append({"check": check_name, "result": "fail", "detail": detail})
            result["uncertainty"].append({"item": f"source metadata:{identifier}", "reason": detail})

        for supplied in supplied_sources:
            if not isinstance(supplied, dict):
                # Plain string sources retain their original discovery behavior.
                continue
            identifier = next((supplied.get(key) for key in ("path", "file", "file_path", "name", "filename", "source") if supplied.get(key)), None)
            if not identifier:
                continue
            matches, resolution_error = resolve_source_docs(docs, identifier)
            if resolution_error or len(matches) != 1:
                metadata_failure(identifier, resolution_error or f"Source metadata reference {identifier!r} did not resolve to one document; no metadata was assigned.")
                continue
            matched = matches[0]
            source_checks.append({
                "check": f"source metadata identity: {identifier}",
                "result": "pass",
                "detail": f"Metadata resolved only to {matched.name} through declared/actual path or unique basename/stem compatibility.",
            })
            for key in ("version", "doi", "citation", "accession", "role"):
                if key in supplied:
                    canonical = json.dumps(supplied[key], ensure_ascii=False, sort_keys=True, default=str)
                    metadata_values.setdefault(id(matched), {}).setdefault(key, {})[canonical] = supplied[key]

        source_records: list[dict[str, Any]] = []
        for doc in docs:
            record = doc.record()
            for key, values in metadata_values.get(id(doc), {}).items():
                if len(values) == 1:
                    record[key] = next(iter(values.values()))
                else:
                    metadata_failure(
                        next(iter(doc.declared_refs), doc.name),
                        f"Conflicting {key} metadata values were supplied for {doc.name}; none was assigned and list order was not used to choose one.",
                    )
            source_records.append(record)
        result["sources"] = source_records
        write_json(out_dir / "source_index.json", source_records)
        write_json(out_dir / "sources.json", source_records)
        for doc in docs:
            if doc.status in {"missing", "unreadable"}:
                result["missing_information"].append(missing(f"source:{doc.name}", doc.error or "Source could not be read."))
        evidence_table = build_evidence_table(graph)
        result["evidence"] = evidence_table
        write_json(out_dir / "evidence.json", evidence_table)
        write_json(out_dir / "graph.json", graph)
        write_json(out_dir / "entities.json", graph.get("entities", []))
        write_json(out_dir / "edges.json", graph.get("edges", []))
        write_json(out_dir / "legend_encoding.json", graph["legend_encoding"])
        write_json(out_dir / "aliases.json", graph.get("aliases", {}))
        uncertainty = result["uncertainty"]
        if graph.get("case_id") not in (None, case_id):
            uncertainty.append({"item": "case_id", "reason": f"Graph case_id={graph.get('case_id')} differs from case case_id={case_id}."})
        checks = verify_graph(graph)
        checks.append({"check": "graph/case identity consistent", "result": "pass" if graph.get("case_id") in (None, case_id) else "fail", "detail": f"case_id={case_id}; graph.case_id={graph.get('case_id')}"})
        checks.extend(source_checks)
        checks.extend(claim_coverage(graph))
        checks.extend(verify_evidence(evidence_table, docs))
        fig_path = out_dir / "figure.svg"
        font = select_font(template.get("fonts", {}).get("preferred"))
        checks.append({"check": "font selection", "result": "pass", "detail": json.dumps(font, ensure_ascii=False)})
        exports: list[str] = []
        if graph.get("mode") == "edit":
            edit_checks, edit_manifest = apply_svg_edits(graph, fig_path, case_path)
            checks.extend(edit_checks)
            write_json(out_dir / "edit_manifest.json", edit_manifest)
            if fig_path.is_file():
                # Source-edit layout coordinates are unnecessary, but entity geometry checks still use explicit coordinates when supplied.
                graph["canvas"] = graph.get("canvas", template.get("canvas", {}))
                width, height = float(graph["canvas"].get("width", 1440)), float(graph["canvas"].get("height", 1100))
            else:
                width, height = 1440, 1100
        else:
            geometry = render_svg(graph, template, font, fig_path)
            write_json(out_dir / "layout.json", geometry)
            checks.extend(verify_layout(graph))
            width, height = graph["canvas"]["width"], graph["canvas"]["height"]
            graph.setdefault("change_log", []).append({"file": "figure.svg", "change": "Deterministic layered SVG generated from graph and encoding table", "reason": "Preserve editable labels, IDs, zones, relations, and legend consistency."})
        # Persist post-layout coordinates and effective encodings.
        write_json(out_dir / "graph.json", graph)
        write_json(out_dir / "entities.json", graph.get("entities", []))
        write_json(out_dir / "edges.json", graph.get("edges", []))
        checks.extend(verify_svg(fig_path, graph))
        if fig_path.is_file():
            exports, export_checks, export_provenance = export_figure(fig_path, out_dir, width, height)
            checks.extend(export_checks)
            write_json(out_dir / "export_report.json", export_provenance)
            result["artifact"] = {"editable_source": "figure.svg", "exports": exports, "preview": "figure.png" if "figure.png" in exports else None}
        else:
            result["missing_information"].append(missing("figure.svg", "No editable figure was produced; see source/edit/render verification."))
        result["verification"] = checks
        result["change_log"] = graph.get("change_log", [])
        result["uncertainty"] = uncertainty
        base_blocked = any(item.get("field") in {"case_id", "output_contract", "graph", "figure.svg"} or str(item.get("field", "")).startswith("source:") for item in result["missing_information"])
        result["case_status"] = result["status"] = combine_status(checks, [], base_blocked)
        result["summary"] = (
            f"{result['case_status']}: {len(graph.get('entities', []))} entities, {len(graph.get('edges', []))} relations; "
            f"editable_source={result['artifact'].get('editable_source')}; exports={result['artifact'].get('exports')}; "
            f"failed_checks={sum(1 for item in checks if item.get('result') == 'fail')}."
        )
        contract_missing = apply_output_contract(result, raw_contract, graph)
        existing_missing = {(item.get("field"), item.get("reason")) for item in result["missing_information"] if isinstance(item, dict)}
        for item in contract_missing:
            marker = (item.get("field"), item.get("reason"))
            if marker not in existing_missing:
                result["missing_information"].append(item)
        if contract_missing:
            result["case_status"] = result["status"] = "blocked"
        # Missing facts are blockers; failed validation makes an attempted case incomplete.
        elif not base_blocked and result["case_status"] == "blocked":
            result["case_status"] = result["status"] = "incomplete"
        sync_contract_status(result, raw_contract)
        write_json(out_dir / "verification.json", verification_report(checks, case_id))
        write_json(out_dir / "change_log.json", result["change_log"])
        write_json(out_dir / "result.json", result)
        result["runtime_seconds"] = round(time.monotonic() - started, 3)
        write_json(out_dir / "result.json", result)
        return 0
    except Exception as exc:
        traceback.print_exc()
        result["parse"]["status"] = result["parse"].get("status", "failed") if result.get("parse") else "failed"
        result["case_status"] = result["status"] = "failed"
        result["summary"] = f"Runtime failed: {type(exc).__name__}: {exc}"
        result.setdefault("missing_information", []).append(missing("runtime", f"{type(exc).__name__}: {exc}"))
        result.setdefault("verification", []).append({"check": "runtime completion", "result": "fail", "detail": traceback.format_exc(limit=4)})
        try:
            apply_output_contract(result, raw_contract, locals().get("graph") or draft)
            write_json(out_dir / "result.json", result)
        except Exception:
            write_json(out_dir / "result.json", result)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
