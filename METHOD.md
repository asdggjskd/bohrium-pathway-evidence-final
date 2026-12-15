# Method, operation, and maintenance

## Scope and interface

This Skill converts supplied biological mechanism material into a reviewable graph and an editable, exportable figure. It does not perform statistical analysis, infer hidden answers, or replace biological judgement. Generic charts, slides, and decorative images are outside its trigger scope.

`run.py` processes exactly one case and resolves resources relative to the Skill directory, never the caller's working directory:

```sh
python3 run.py --case /input/case.json --out /app/output --prepare
python3 run.py --case /input/case.json --out /app/output --graph /app/work/graph.json
```

Preparation inventories actual sources and writes an honest incomplete result before detailed processing. The second call uses only runtime files and the Agent-reviewed graph. An optional `--work-dir` defaults to `/app/work` when writable and otherwise to `<out>/work`. No network, external API, LLM service, login, or persistent user state is required by the scripts.

## Dependencies and graceful degradation

Python 3.10+ and the standard library are sufficient for source parsing, validation, layout, and SVG generation. Rendering probes CairoSVG, `rsvg-convert`, LibreOffice, and PyMuPDF in that order; PDF-to-PNG uses `pdftoppm`, then PyMuPDF. `probe.json` records actual Python modules, commands, fonts, and availability. Font discovery tries `fc-list`, CJK fonts, and metric-compatible common faces. Substitution is disclosed in `verification`.

A missing renderer does not create a fake preview and prevents `complete`. A missing font does not prevent editable SVG delivery but is disclosed. For the PyMuPDF backend, only a mathematically solid, opaque, one-stop local linear gradient may be flattened to its equivalent color in an in-memory conversion copy; unsupported paint semantics fail that backend rather than producing black or misleading shapes. Delivered SVG bytes are not rewritten by this export fallback. The Skill package contains UTF-8 text resources only; generated SVG, PDF, PNG, caches, and logs are runtime artifacts rather than packaged resources.

## Source-statement coverage and scientific representation

The Agent first creates `source_claims`: one record per relevant input assertion or visible source claim. Each record has a stable ID, actual source locator, quote, disposition (`represented`, `context_only`, `uncertain`, or `excluded`), and arrays of linked entity/edge IDs. Uncertain and excluded records require a reason. The ledger covers parallel branches, convergence, feedback, transport, entity identity, compartment, and required visual/data encodings rather than only the main cascade.

`graph.json` separates biological claims from drawing operations. Entity `kind` is `gene`, `protein`, `complex`, `cell`, or `compartment`; `compartment` selects a zone. Source spelling remains in `name`; aliases contain source-provided alternatives only. The same biological entity in distinct source-supported locations or states receives distinct IDs and explicit labels. Same-name genes and proteins are not merged.

Edges have existing endpoints and one of five kinds: `activate`, `inhibit`, `bind`, `modify`, or `transport`. Direction follows the stated regulator/target or source/destination, not pathway familiarity. Modification labels preserve the stated type. Feedback remains directed and is routed separately. Uncertain relations stay in `uncertainty` instead of becoming definite edges. Detailed ambiguous-case rules are in `references/mechanism-review.md`.

The ledger and review are persisted as `source_claims.json` and `review.json`, and are also available in `result.json`. `review.source_coverage` and `review.direction_and_semantics` use `reviewed_ids`; a `checked` status is valid only when these lists cover every current claim or edge. Missing advisory review records produce warnings, while invalid ledger links and inconsistent checked records fail validation.

## Text and visual provenance

Evidence accepts `source`, `page`, `row`, `field`, and `quote`; at least one locator is required. Text quotes are recovered from case JSON, task/source text, tables, or extracted PDF pages. Whitespace normalization handles line wrapping only. Source records retain supplied path/name, SHA-256 when readable, extraction method, page count, and available version/DOI/accession metadata.

For a mechanism visible only in an actual source figure or rendered PDF page, `evidence_type="visual"` requires source, page, an exact visible label/caption as quote, a specific observation, and a visual-review record identifying the inspected page image and Agent reviewer. The validator checks this provenance structure without claiming to automate visual or biological correctness. Uninspected images, invented observations, and OCR coincidence are not valid substitutes for reading the figure.

`entities.json` and `edges.json` retain evidence attached to each claim; `evidence.json` includes source-ledger provenance. `change_log.json` records generation or individual source edits and reasons. `sources.json` inventories files and does not imply that unread files were reviewed.

## Flow-ranked adaptive layout

The renderer computes a stable topological ordering over non-feedback edges, excluding explicit feedback and backward-zone relations. Entities are ordered by flow rank and original input order within each compartment. Non-membrane automatic zones wrap into rows when their actual label-aware widths exceed the usable canvas; row and zone heights expand instead of shrinking labels or dropping entities. Membrane zones remain a single band so transmembrane shapes can cross it. Explicit x/y coordinates are preserved and can override an entire affected zone's automatic row arrangement.

`layout.json` records the algorithm version, flow ranks, row membership, explicit zones, and final geometry. Verification checks node overlap, zone membership, membrane intersection, adaptive-row assignment, and same-row non-feedback inversions. Cyclic or ambiguous layouts can produce a warning requiring visual review; the algorithm never reverses an edge to make the picture look ordered.

The standard zones are extracellular, membrane, cytoplasm, and nucleus. A custom zone is allowed when supported by the task. Explicit coordinates are intended for a demonstrated topology or density problem, not as a substitute for source review.

## Encoding and editable rendering

`legend_encoding.json` maps visual channels to graph data fields. Entity shape and font style encode entity kind; line, dash, and terminal encode relation kind. Numeric expression can drive node fill, evidence strength can drive edge width, and an explicit numeric entity field can drive node size only when supplied. Missing values use a disclosed neutral style. Legend entries are generated from this table rather than separately hand-authored.

SVG groups are named `background`, `zones`, `edges`, `nodes`, `labels`, and `legend`; every principal mark has an ID and text remains `<text>`. Coordinates are computed before serialization. Generated pathway SVG contains no substituted raster. PDF and PNG exports are probed and checked for actual existence, decodability, dimensions, and nonblank content. A `pdf_preview` contract field maps to the real PDF, not the PNG preview.

## Source-preserving edits

For `mode="edit"`, `base_svg` identifies an original editable SVG. Each edit has `target_id`, operation (`text`, `attribute`, or `remove`), reason, and evidence. The original XML tree, comments, unrelated text, and unrelated element IDs are retained. A text edit requires exactly one editable SVG text element in the selected target domain; multi-text groups, vector-only targets, null replacements, missing targets, and duplicate IDs fail explicitly rather than guessing. `edit_manifest.json` identifies unchanged versus targeted elements and exports derive from the edited SVG. Office formats and raster images are not treated as editable SVG sources.

## Result contract and status

`parse.status` describes input reading; `case_status` describes task completion. Contract values are auto-mapped for common artifact/evidence/export/review fields and can be explicitly supplied in `graph.contract_values`. Unresolved required fields receive structured `missing_information` and block completion.

`complete` requires supported entity/edge claims, recovered text or structurally valid visual provenance, valid graph/layout/encoding, real editable and requested export artifacts, and a readable nonblank preview. Missing required input is `blocked`; attempted validation/export failure is `incomplete`; runtime exceptions are `failed`. `warn` records advisory omissions or unresolved review requirements and must be resolved or disclosed, never silently deleted. Partial artifacts are saved early and are not mislabeled as successful.

## Reusable controls and maintenance

Run the standard-library self-check from any working directory:

```sh
python3 scripts/selfcheck.py --out /tmp/pathway-selfcheck
```

The script uses explicit paths and runs marked synthetic controls for the ordinary example, a denser branch/feedback/multi-zone graph, repeat-run determinism, missing input, and an intentionally invalid ledger reference. It writes `selfcheck-report.json` and returns nonzero on a failed expectation. These controls demonstrate software behavior and review-chain integrity; they are not formal cases, biological reference diagrams, whiteboards, or predictors of official scores.

Direct PNG/SVG inspection remains necessary after rendering. When maintaining the Skill, preserve original case IDs, evidence locators, output-contract fields, source-edit guarantees, explicit coordinates, and failure semantics. Add generic rules only; never add hidden-case labels, page-specific answers, precomputed formal outputs, credentials, caches, or machine-specific absolute paths.

## Limitations

The tool does not replace biological interpretation, ontology governance, statistical analysis, or expert review of complex notation. Source-statement coverage depends on the Agent actually reading all relevant materials. Visual provenance depends on actual page inspection. Topological ranks and adaptive rows improve layout consistency but do not prove mechanism direction or completeness. Dense graphs and conflicting source representations may still require explicit coordinates and disclosed uncertainty.
