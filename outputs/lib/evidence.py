"""Evidence table construction and source quote recovery."""
from __future__ import annotations

from typing import Any

from caseio import SourceDoc, collect_evidence, find_quote


def build_evidence_table(graph: dict[str, Any]) -> list[dict[str, Any]]:
    table = []
    for index, item in enumerate(collect_evidence(graph), start=1):
        record = dict(item)
        record.setdefault("evidence_id", f"ev-{index:03d}")
        record.setdefault("claim", "unspecified claim")
        table.append(record)
    return table


def verify_evidence(table: list[dict[str, Any]], docs: list[SourceDoc]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    if not table:
        return [{"check": "evidence present", "result": "fail", "detail": "No evidence objects were supplied."}]
    recovered = 0
    for item in table:
        found, detail = find_quote(item, docs)
        item["recovery"] = {"result": "pass" if found else "fail", "detail": detail}
        if found and detail.startswith("Agent visual review"):
            item["recovery"]["method"] = "agent_visual_review"
        if found:
            recovered += 1
        has_locator = any(item.get(key) not in (None, "") for key in ("source", "page", "row", "field"))
        if not has_locator:
            found = False
            item["recovery"] = {"result": "fail", "detail": "No source, page, row, or field locator."}
        checks.append({
            "check": f"evidence {item.get('evidence_id')} quote recovery",
            "result": "pass" if found else "fail",
            "detail": item["recovery"]["detail"],
            "element_id": item.get("element_id"),
        })
    visual_scope = any(
        doc.visual is not None or (doc.kind == "pdf" and doc.status == "empty") for doc in docs
    ) or any(isinstance(item.get("visual_review"), dict) for item in table)
    summary_detail = (
        f"{recovered}/{len(table)} evidence records accepted through text recovery or a validated Agent visual-review binding; "
        "visual semantics require native/LLM review."
        if visual_scope else f"{recovered}/{len(table)} quotes found; each item also requires a locator."
    )
    checks.insert(0, {
        "check": "evidence quote recovery summary",
        "result": "pass" if recovered == len(table) and all(item["recovery"]["result"] == "pass" for item in table) else "fail",
        "detail": summary_detail,
    })
    unread = [doc for doc in docs if doc.status in {"missing", "unreadable"}]
    checks.append({
        "check": "declared source readability",
        "result": "fail" if unread else "pass",
        "detail": "All declared sources readable." if not unread else "; ".join(f"{doc.name}: {doc.error}" for doc in unread),
    })
    return checks


def claim_coverage(graph: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    for entity in graph.get("entities", []):
        checks.append({
            "check": f"entity {entity.get('id', '<missing>')} evidence",
            "result": "pass" if entity.get("evidence") else "fail",
            "detail": "Entity identity, kind, and compartment require source support; ambiguous attributes belong in uncertainty.",
        })
    for index, edge in enumerate(graph.get("edges", []), start=1):
        checks.append({
            "check": f"edge {edge.get('id', index)} evidence",
            "result": "pass" if edge.get("evidence") else "fail",
            "detail": f"{edge.get('src')} -> {edge.get('dst')} ({edge.get('kind')})",
        })
    for edit in graph.get("edits", []):
        checks.append({
            "check": f"edit {edit.get('target_id')} evidence",
            "result": "pass" if edit.get("evidence") else "fail",
            "detail": edit.get("reason"),
        })
    return checks
