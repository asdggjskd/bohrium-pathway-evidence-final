#!/usr/bin/env python3
"""Run marked synthetic controls and write an honest machine-readable report."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="Directory for generated synthetic-control outputs")
    parser.add_argument("--skill-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    skill_dir = args.skill_dir.resolve()
    out_root = Path(args.out).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema_version": "pathway-evidence-selfcheck/v1",
        "scope": "Synthetic software controls only; not formal cases, biological validation, whiteboards, or score predictions.",
        "skill_dir": str(skill_dir),
        "checks": [],
        "runs": [],
    }

    def record(name: str, passed: bool, detail: Any) -> None:
        report["checks"].append({"check": name, "result": "pass" if passed else "fail", "detail": detail})

    def run_case(name: str, case: Path, graph: Path | None = None) -> tuple[dict[str, Any], Path]:
        destination = out_root / name
        work = out_root / f"{name}-work"
        command = [sys.executable, str(skill_dir / "run.py"), "--case", str(case), "--out", str(destination), "--work-dir", str(work)]
        if graph is not None:
            command.extend(["--graph", str(graph)])
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        result_path = destination / "result.json"
        result = load_json(result_path) if result_path.is_file() else {}
        report["runs"].append({
            "name": name,
            "command": command,
            "returncode": completed.returncode,
            "stdout": completed.stdout[-2000:],
            "stderr": completed.stderr[-2000:],
            "result_exists": result_path.is_file(),
        })
        record(f"{name} process", completed.returncode == 0 and bool(result), f"returncode={completed.returncode}; result_exists={result_path.is_file()}")
        return result, destination

    try:
        example, example_dir = run_case(
            "example",
            skill_dir / "examples" / "example_case.json",
            skill_dir / "examples" / "example_graph.json",
        )
        record("example complete", example.get("case_status") == "complete", example.get("summary"))
        record("example claim ledger", len(example.get("source_claims", [])) == 9, f"claims={len(example.get('source_claims', []))}")
        record("example exports", all((example_dir / name).is_file() and (example_dir / name).stat().st_size > 100 for name in ("figure.svg", "figure.pdf", "figure.png")), example.get("artifact"))
        example_checks = example.get("verification", [])
        record("example has no failed checks", not any(item.get("result") == "fail" for item in example_checks), [item for item in example_checks if item.get("result") == "fail"])
        record("example visual review remains honestly pending", any(item.get("check") == "review.visual pending or unavailable" and item.get("result") == "warn" for item in example_checks), "Packaged fixture must not claim a fresh visual inspection.")

        topology_results = []
        topology_dirs = []
        for name in ("topology-a", "topology-b"):
            result, destination = run_case(
                name,
                skill_dir / "examples" / "topology_case.json",
                skill_dir / "examples" / "topology_graph.json",
            )
            topology_results.append(result)
            topology_dirs.append(destination)
            record(f"{name} complete", result.get("case_status") == "complete", result.get("summary"))
            record(f"{name} claim ledger", len(result.get("source_claims", [])) == 13, f"claims={len(result.get('source_claims', []))}")
            record(f"{name} exports", all((destination / item).is_file() and (destination / item).stat().st_size > 100 for item in ("figure.svg", "figure.pdf", "figure.png")), result.get("artifact"))
            record(f"{name} has no failed checks", not any(item.get("result") == "fail" for item in result.get("verification", [])), [item for item in result.get("verification", []) if item.get("result") == "fail"])
        topology_graph = load_json(topology_dirs[0] / "graph.json")
        topology_layout = load_json(topology_dirs[0] / "layout.json")
        entities = {item["id"]: item for item in topology_graph.get("entities", [])}
        cytoplasm_rows = {item.get("_layout_row") for item in entities.values() if item.get("compartment") == "cytoplasm"}
        record("adaptive rows used", len(cytoplasm_rows) >= 2, f"cytoplasm_rows={sorted(cytoplasm_rows, key=str)}")
        record("flow ranks restore unordered input", entities["p1"]["x"] < entities["p2"]["x"] and entities["p1"]["x"] < entities["p5"]["x"] and entities["n7"]["x"] < entities["g1"]["x"] and entities["n7"]["x"] < entities["g2"]["x"], topology_layout.get("flow_ranks"))
        record("feedback preserved", any(item.get("id") == "e10" and item.get("feedback") is True and item.get("kind") == "inhibit" for item in topology_graph.get("edges", [])), "e10 must remain directed inhibition from P8 to P1.")
        record("membrane intersection", any(item.get("check") == "transmembrane elements intersect membrane band" and item.get("result") == "pass" for item in topology_results[0].get("verification", [])), "Synthetic receptor must cross the membrane band.")
        record("repeat SVG deterministic", sha256(topology_dirs[0] / "figure.svg") == sha256(topology_dirs[1] / "figure.svg"), {"a": sha256(topology_dirs[0] / "figure.svg"), "b": sha256(topology_dirs[1] / "figure.svg")})
        record("repeat layout deterministic", sha256(topology_dirs[0] / "layout.json") == sha256(topology_dirs[1] / "layout.json"), "layout.json bytes must match for identical input and environment.")

        missing, missing_dir = run_case("missing", skill_dir / "examples" / "missing_case.json")
        record("missing input blocked", missing.get("case_status") == "blocked" and bool(missing.get("missing_information")), missing.get("summary"))
        record("missing input has no placeholder figure", not (missing_dir / "figure.svg").exists(), "No placeholder SVG is allowed.")

        broken_graph = load_json(skill_dir / "examples" / "topology_graph.json")
        broken_graph["source_claims"][0]["entity_ids"] = ["not-present"]
        broken_path = out_root / "broken-ledger-graph.json"
        write_json(broken_path, broken_graph)
        broken, _ = run_case("broken-ledger", skill_dir / "examples" / "topology_case.json", broken_path)
        record("broken ledger rejected", broken.get("case_status") == "incomplete" and any(item.get("check") == "source claim tc-01 links resolve" and item.get("result") == "fail" for item in broken.get("verification", [])), broken.get("summary"))

        sys.path.insert(0, str(skill_dir / "lib"))
        from evidence import source_claim_coverage, verify_evidence  # noqa: E402

        visual_base = {
            "evidence_id": "visual-control",
            "source": "synthetic.pdf",
            "page": 1,
            "quote": "Visible label",
            "observation": "Synthetic structural validator control only.",
        }
        invalid_visual = verify_evidence([dict(visual_base)], [])
        record("incomplete visual provenance rejected", any(item.get("result") == "fail" for item in invalid_visual), invalid_visual)
        complete_visual = dict(visual_base)
        complete_visual["evidence_type"] = "visual"
        complete_visual["visual_review"] = {"status": "checked", "artifact": "synthetic-page.png", "reviewer": "Agent", "notes": "Structure-only control; no image content is asserted."}
        valid_visual = verify_evidence([complete_visual], [])
        record("visual provenance structure distinguished from text recovery", all(item.get("result") == "pass" for item in valid_visual), valid_visual)
        ledger_warning = source_claim_coverage({"entities": [], "edges": []})
        record("missing ledger is advisory", ledger_warning and ledger_warning[0].get("result") == "warn", ledger_warning)
    except Exception as exc:
        record("selfcheck exception", False, f"{type(exc).__name__}: {exc}")

    report["counts"] = {
        result: sum(1 for item in report["checks"] if item["result"] == result)
        for result in ("pass", "fail")
    }
    report["status"] = "pass" if report["counts"]["fail"] == 0 else "fail"
    write_json(out_root / "selfcheck-report.json", report)
    print(json.dumps({"status": report["status"], "counts": report["counts"], "report": str(out_root / "selfcheck-report.json")}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
