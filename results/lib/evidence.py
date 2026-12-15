"""Evidence recovery, source-statement coverage, and review-record checks."""
from __future__ import annotations

from typing import Any

from caseio import SourceDoc, collect_evidence, find_quote


def check(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"check": name, "result": "pass" if passed else "fail", "detail": detail}


def warning(name: str, detail: str) -> dict[str, Any]:
    return {"check": name, "result": "warn", "detail": detail}


def build_evidence_table(graph: dict[str, Any]) -> list[dict[str, Any]]:
    table = []
    for index, item in enumerate(collect_evidence(graph), start=1):
        record = dict(item)
        record.setdefault("evidence_id", f"ev-{index:03d}")
        record.setdefault("claim", "unspecified claim")
        table.append(record)
    return table


def verify_evidence(table: list[dict[str, Any]], docs: list[SourceDoc]) -> list[dict[str, Any]]:
    """Recover text quotes and validate, but do not semantically prejudge, visual records."""
    checks: list[dict[str, Any]] = []
    if not table:
        return [check("evidence present", False, "No evidence objects were supplied.")]
    recovered = 0
    visual_records = 0
    for item in table:
        has_locator = any(item.get(key) not in (None, "") for key in ("source", "page", "row", "field"))
        if item.get("evidence_type") == "visual":
            visual_records += 1
            review = item.get("visual_review") if isinstance(item.get("visual_review"), dict) else {}
            missing = [
                field for field, valid in (
                    ("source", item.get("source") not in (None, "")),
                    ("page", item.get("page") not in (None, "")),
                    ("quote", isinstance(item.get("quote"), str) and bool(item.get("quote", "").strip())),
                    ("observation", isinstance(item.get("observation"), str) and bool(item.get("observation", "").strip())),
                    ("visual_review.status=checked", review.get("status") == "checked"),
                    ("visual_review.artifact", bool(review.get("artifact"))),
                    ("visual_review.reviewer", bool(review.get("reviewer"))),
                ) if not valid
            ]
            found = not missing
            detail = (
                "Agent-recorded visual provenance is structurally complete; biological correctness remains subject to native/LLM review."
                if found else "Incomplete visual provenance: " + ", ".join(missing)
            )
            item["recovery"] = {"result": "pass" if found else "fail", "detail": detail}
            check_name = f"evidence {item.get('evidence_id')} visual provenance"
        else:
            found, detail = find_quote(item, docs)
            if not has_locator:
                found = False
                detail = "No source, page, row, or field locator."
            item["recovery"] = {"result": "pass" if found else "fail", "detail": detail}
            check_name = f"evidence {item.get('evidence_id')} quote recovery"
        if found:
            recovered += 1
        checks.append({
            "check": check_name,
            "result": "pass" if found else "fail",
            "detail": item["recovery"]["detail"],
            "element_id": item.get("element_id"),
        })
    checks.insert(0, check(
        "evidence quote recovery summary",
        recovered == len(table) and all(item["recovery"]["result"] == "pass" for item in table),
        f"{recovered}/{len(table)} evidence records passed; visual_records={visual_records}. Text quotes require recovery and every record requires a locator.",
    ))
    unread = [doc for doc in docs if doc.status in {"missing", "unreadable"}]
    checks.append(check(
        "declared source readability",
        not unread,
        "All declared sources readable." if not unread else "; ".join(f"{doc.name}: {doc.error}" for doc in unread),
    ))
    return checks


def claim_coverage(graph: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    for entity in graph.get("entities", []):
        checks.append(check(
            f"entity {entity.get('id', '<missing>')} evidence",
            bool(entity.get("evidence")),
            "Entity identity, kind, and compartment require source support; ambiguous attributes belong in uncertainty.",
        ))
    for index, edge in enumerate(graph.get("edges", []), start=1):
        checks.append(check(
            f"edge {edge.get('id', index)} evidence",
            bool(edge.get("evidence")),
            f"{edge.get('src')} -> {edge.get('dst')} ({edge.get('kind')})",
        ))
    for edit in graph.get("edits", []):
        checks.append(check(
            f"edit {edit.get('target_id')} evidence",
            bool(edit.get("evidence")),
            str(edit.get("reason")),
        ))
    return checks


def source_claim_coverage(graph: dict[str, Any]) -> list[dict[str, Any]]:
    """Check ledger integrity; absence is a warning, contradictory records are failures."""
    raw_claims = graph.get("source_claims")
    if raw_claims in (None, []):
        return [warning(
            "source statement ledger",
            "No source_claims ledger was supplied. The Agent must enumerate each relevant input statement and its represented/context-only/uncertain/excluded disposition before final review.",
        )]
    if not isinstance(raw_claims, list):
        return [check("source statement ledger", False, "source_claims must be an array.")]
    claims = [item for item in raw_claims if isinstance(item, dict)]
    checks: list[dict[str, Any]] = []
    if len(claims) != len(raw_claims):
        checks.append(check("source statement records are objects", False, "Every source_claims item must be an object."))
    ids = [str(item.get("id", "")) for item in claims]
    checks.append(check("source claim IDs unique and nonempty", bool(claims) and all(ids) and len(ids) == len(set(ids)), f"{len(set(ids))} unique IDs for {len(ids)} claims."))
    entity_ids = {str(item.get("id")) for item in graph.get("entities", []) if isinstance(item, dict)}
    edge_ids = {str(item.get("id") or f"edge-{index}") for index, item in enumerate(graph.get("edges", []), start=1) if isinstance(item, dict)}
    allowed = {"represented", "context_only", "uncertain", "excluded"}
    linked_entities: set[str] = set()
    linked_edges: set[str] = set()
    for index, claim in enumerate(claims, start=1):
        claim_id = str(claim.get("id") or f"claim-{index}")
        disposition = claim.get("disposition")
        entity_links = {str(item) for item in claim.get("entity_ids", [])} if isinstance(claim.get("entity_ids"), list) else set()
        edge_links = {str(item) for item in claim.get("edge_ids", [])} if isinstance(claim.get("edge_ids"), list) else set()
        invalid = sorted((entity_links - entity_ids) | (edge_links - edge_ids))
        checks.append(check(
            f"source claim {claim_id} links resolve",
            not invalid and isinstance(claim.get("entity_ids", []), list) and isinstance(claim.get("edge_ids", []), list),
            f"entity_ids={sorted(entity_links)}; edge_ids={sorted(edge_links)}; invalid={invalid}.",
        ))
        valid_disposition = disposition in allowed
        represented_has_target = disposition != "represented" or bool(entity_links or edge_links)
        reason = claim.get("reason")
        reason_present = disposition not in {"uncertain", "excluded"} or (isinstance(reason, str) and bool(reason.strip()))
        checks.append(check(
            f"source claim {claim_id} disposition",
            valid_disposition and represented_has_target and reason_present,
            f"disposition={disposition}; represented claims need a graph link; uncertain/excluded claims need a reason.",
        ))
        if disposition == "represented":
            linked_entities.update(entity_links)
            linked_edges.update(edge_links)
    missing_entities = sorted(entity_ids - linked_entities)
    missing_edges = sorted(edge_ids - linked_edges)
    coverage_check = check(
        "represented claims link all graph elements",
        not missing_entities and not missing_edges,
        f"Unlinked entities={missing_entities}; unlinked edges={missing_edges}.",
    )
    # Keep this advisory for legacy graphs; explicit broken links above remain hard failures.
    if coverage_check["result"] == "fail":
        coverage_check["result"] = "warn"
        coverage_check["detail"] += " Direct item evidence remains mandatory; the ledger should nevertheless be reconciled."
    checks.append(coverage_check)
    if any(item.get("disposition") == "uncertain" for item in claims) and not graph.get("uncertainty"):
        checks.append(warning("uncertain source claims disclosed", "At least one source claim is uncertain but graph.uncertainty is empty."))
    checks.extend(review_record_checks(graph, ids, sorted(edge_ids)))
    return checks


def review_record_checks(graph: dict[str, Any], claim_ids: list[str], edge_ids: list[str]) -> list[dict[str, Any]]:
    review = graph.get("review")
    if not isinstance(review, dict) or not review:
        return [warning("structured scientific and visual review", "review.source_coverage, review.direction_and_semantics, and review.visual are not recorded.")]
    checks: list[dict[str, Any]] = []
    for key, expected, label in (
        ("source_coverage", set(claim_ids), "claim"),
        ("direction_and_semantics", set(edge_ids), "edge"),
    ):
        section = review.get(key)
        if not isinstance(section, dict):
            checks.append(warning(f"review.{key}", f"No structured {key} review was recorded."))
            continue
        status = section.get("status")
        actual = {str(item) for item in section.get("reviewed_ids", [])} if isinstance(section.get("reviewed_ids"), list) else set()
        checks.append(check(
            f"review.{key} complete when checked",
            status != "checked" or actual == expected,
            f"status={status}; expected {label} IDs={sorted(expected)}; reviewed={sorted(actual)}. A checked review must cover every current {label}.",
        ))
    visual = review.get("visual")
    if not isinstance(visual, dict):
        checks.append(warning("review.visual", "No visual inspection record was supplied."))
    elif visual.get("status") == "checked":
        checks.append(check(
            "review.visual checked record",
            bool(visual.get("artifact")) and isinstance(visual.get("notes"), str) and bool(visual.get("notes", "").strip()),
            "A checked visual review requires the inspected artifact and concrete observations; this record does not automate biological judgement.",
        ))
    else:
        checks.append(warning("review.visual pending or unavailable", f"status={visual.get('status')}; reason={visual.get('reason', 'not stated')}"))
    return checks
