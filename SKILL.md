---
name: pathway-evidence
description: Create or edit an evidence-bound biological mechanism or pathway diagram from provided scientific material; write editable SVG, PDF/PNG, provenance, and result.json. Not for generic charts, statistics, slides, or decorative images.
---
## Workflow
1. Read actual `/input/case.json`, `/input/task.md`, output contract, and source files; inspect supplied diagrams/tables, not just extracted text. Preserve IDs, filenames, limits, and naming verbatim. Resolve `SKILL_DIR` to this Skill directory.
2. Run `python3 "$SKILL_DIR/run.py" --case /input/case.json --out /app/output --prepare`, then inspect `probe.json`, `source_index.json`, and `graph.draft.json` against the originals.
3. Write `/app/work/graph.json` from `schema/graph.schema.json`: cover supported entities and interactions, including explicit parallel branches, feedback and modified/relocated states. Distinguish genes/proteins, complexes/family members and cell types/compartments; preserve provided IDs, literal labels, direction, locations and intermediate steps, without collapsing a stated modification or transport route into generic activation. Use distinct IDs for distinct objects; set four zones and true transmembrane geometry. Give each scientific claim a verbatim quote with source and a page, row or field locator; retain `contract_values` for unmapped fields and uncertainty rather than guessing.
4. For source edits use `mode=edit`, actual `base_svg`, the post-edit graph, and `edits` on existing SVG IDs only; preserve all unrelated layers, text, and elements.
5. Run `python3 "$SKILL_DIR/run.py" --case /input/case.json --out /app/output --graph /app/work/graph.json`; default detection also accepts `/app/work/graph.json` or an embedded case graph.
6. Inspect `figure.png`, editable `figure.svg`, and `export_report.json`; resolve failed checks before completion. Entities, edges, actual legend marks, and declared shape/line encodings must agree; PDF/PNG must be real nonblank exports.
## Scientific and status rules
- Gene labels italic, protein labels upright, species prefixes unchanged; use shape plus color. Only activate/inhibit/bind/modify/transport edges with existing endpoints and correct direction; true transmembrane entities cross the membrane band.
- Generate legend/marks from `legend_encoding.json`; color/width/size encode only supplied data. Every quantitative value must occur in its evidence quote; ambiguous names or directions stay uncertain.
- Mirror `case_id` and every output-contract key at result root. Separate parse status from case status: missing required input=`blocked`, failed validation/export=`incomplete`, all checks passed=`complete`; never change the status to conceal an error.
Keep valid partial artifacts early. On missing fonts/renderers use only fallbacks recorded in `probe.json`, `export_report.json`, and `METHOD.md`; on uncertain facts use `uncertainty`/`missing_information`, not invented entities or placeholder success.
See `METHOD.md` for dependencies, intermediate files, source-edit guarantees, failure recovery, and `examples/` for the marked synthetic fixture (not a formal answer).
