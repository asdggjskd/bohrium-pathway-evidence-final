---
name: pathway-evidence
description: Create or edit an evidence-bound biological mechanism or pathway diagram from provided scientific material; write editable SVG, PDF/PNG, provenance, and result.json. Not for generic charts, statistics, slides, or decorative images.
---
## Workflow
1. Read actual `/input/case.json`, `/input/task.md`, output contract, and source files; preserve IDs, filenames, limits, and naming verbatim. Resolve `SKILL_DIR` to this Skill directory.
2. Run `python3 "$SKILL_DIR/run.py" --case /input/case.json --out /app/output --prepare`, then inspect `probe.json`, `source_index.json`, and `graph.draft.json` against the originals.
3. Write `/app/work/graph.json` from `schema/graph.schema.json`: all supported entities/edges, four zones, transmembrane geometry, uncertainty, and `contract_values` for fields without an obvious automatic mapping. Each scientific claim needs a verbatim quote with source/page/field; never use remembered pathway facts.
4. For source edits use `mode=edit`, actual `base_svg`, the post-edit graph, and `edits` on existing SVG IDs only; preserve all unrelated layers, text, and elements. Select an existing `text`/`tspan` ID or a group containing exactly one text element. The resulting visible text must equal the request; null, vector-only, or ambiguous multi-text targets fail without a success record.
5. Run `python3 "$SKILL_DIR/run.py" --case /input/case.json --out /app/output --graph /app/work/graph.json`; default detection also accepts `/app/work/graph.json` or an embedded case graph.
6. Inspect `figure.png` and editable `figure.svg`; fix failures in `verification.json`/`result.json` and rerun. Ensure entities, edges, legends, and encoding tables agree; PDF/PNG must be real nonblank exports with the requested labels and fills visibly preserved.
## Scientific and status rules
- Gene labels italic, protein labels upright, species prefixes unchanged; use shape plus color. Only activate/inhibit/bind/modify/transport edges with existing endpoints and correct direction; true transmembrane entities cross the membrane band.
- Generate legend/marks from `legend_encoding.json`; color/width/size encode only supplied data. Every quantitative value must occur in its evidence quote; ambiguous names or directions stay uncertain.
- Mirror `case_id` and every output-contract key at result root. Separate parse status from case status: missing required input=`blocked`, failed validation/export=`incomplete`, all checks passed=`complete`; never change the status to conceal an error.
Keep valid partial artifacts early. On missing fonts/renderers use only fallbacks recorded in `probe.json`, `export_report.json`, and `METHOD.md`; on uncertain facts use `uncertainty`/`missing_information`, not invented entities or placeholder success.
See `METHOD.md` for dependencies, intermediate files, source-edit guarantees, failure recovery, and `examples/` for the marked synthetic fixture (not a formal answer).
