# Method, operation, and maintenance

## Interface

`run.py` always processes one case. Paths are explicit and never depend on the caller's working directory.

```sh
python3 run.py --case /input/case.json --out /app/output --prepare
python3 run.py --case /input/case.json --out /app/output --graph /app/work/graph.json
```

Preparation inventories sources and writes a minimal incomplete result. The second call uses only files available at runtime. It writes intermediate `brief.json`, `graph.json`, `entities.json`, `edges.json`, `legend_encoding.json`, then editable `figure.svg`, real exports when a renderer is available, and `result.json`. An optional `--work-dir` defaults to `/app/work` when writable and otherwise to `<out>/work`. No network, external API, LLM service, login, or persistent user state is used.

## Required resources and degradation

Python 3.10+ is sufficient for validation and SVG generation. Rendering probes CairoSVG, `rsvg-convert`, LibreOffice, and PyMuPDF in that order; PDF-to-PNG uses `pdftoppm`, then PyMuPDF. `probe.json` records Python, importable modules, commands, and fonts. Font discovery tries `fc-list`, CJK fonts, and metric-compatible common faces. Substitution is recorded in `verification`. A missing renderer does not create a fake preview and prevents `complete` status. A missing font does not prevent SVG delivery but is disclosed.

The submitted package contains text resources only. Runtime-generated SVG, PDF, PNG, caches, and logs are output artifacts, not Skill resources.

## Scientific intermediate representation

`graph.json` separates biological claims from drawing operations. Entity `kind` is `gene`, `protein`, `complex`, `cell`, or `compartment`; `compartment` selects a zone. A protein in `membrane` with `transmembrane=true` crosses the membrane band. `aliases` record source-provided names only and are never silently substituted for the display name. The same protein in two states/locations needs distinct IDs and explicit labels/compartments.

Edges have existing endpoints and one of five kinds: activation, inhibition, binding, modification, or transport. Their line and terminal encodings are defined in `legend_encoding.json`. Feedback relations remain directed and are routed separately from the main cascade. Uncertain relations should be represented in `uncertainty`, not promoted to definite edges.

The four standard zones are extracellular, membrane, cytoplasm, and nucleus. A task that does not support a zone may explain this in `uncertainty`; the preparation draft retains the standard zones for review. Explicit node `x`, `y`, `width`, or `height` values are optional escape hatches for dense notation.

## Evidence and provenance

Evidence accepts `source`, `page`, `row`, `field`, and `quote`; at least one source locator is required. Quotes are checked against text in case JSON, task/source text files, CSV tables, or extracted PDF pages. Whitespace normalization is used only for line-wrap differences. The original quote remains unchanged in output. Source records include supplied path/name, SHA-256 when readable, extraction method, and page count. Case/task versions are retained when present.

`entities.json` and `edges.json` retain the evidence attached to each claim. `change_log.json` records generation or individual source edits and reasons. `sources.json` is an inventory, not a claim that unread files were reviewed.

## Encoding and editable rendering

`legend_encoding.json` maps visual channels to graph data fields. Entity shape and font style encode entity kind; line/terminal encoding maps edge kind. Numeric expression can drive node fill, evidence strength can drive edge width, and an explicit numeric entity field can drive node size only when supplied. Missing values use a disclosed neutral style. Legend entries are generated from this table, never separately hand-authored.

SVG groups are named `background`, `zones`, `edges`, `nodes`, `labels`, and `legend`; every principal mark has an ID and text remains `<text>`. Coordinates are computed before serialization. Fonts use the selected runtime family with generic fallbacks. No raster is embedded in generated pathway SVG.

The PyMuPDF fallback uses an in-memory conversion copy for a measured paint-compatibility defect. A local `linearGradient` is flattened only when it has one opaque stop and an explicit inline/attribute `#RGB` or `#RRGGBB` stop-color. Gradient inheritance, non-default spread, ancestor stop-opacity, stop-affecting stylesheets, and unresolved or conflicting paint URLs are rejected for this backend rather than silently becoming black. Another available renderer may still handle the original SVG. The delivered `figure.svg` is not rewritten by this conversion, and `export_report.json` records the number of flattened paint references. Dash geometry, rounded rectangles, text, and font declarations are not changed by this limited fallback.

## Source-preserving edits

For `mode="edit"`, `base_svg` must identify an original editable SVG. Each edit has `target_id`, an operation (`text`, `attribute`, or `remove`), and a reason/evidence record. Text edits select an existing SVG `text`/`tspan` or a group containing exactly one text element; comments, titles, metadata, and other non-text content are not editable text targets. The selected text domain is updated as a whole, and its actual visible text must equal the requested value. Null values, vector-only groups, duplicate target IDs, and ambiguous multi-text groups fail without a successful edit record; an explicit empty string deliberately clears text. Missing targets block completion.

The input SVG bytes are not modified. Unrelated element IDs, comments, geometry, and nonvisible metadata are preserved at XML-element level; nested descendants of a successfully edited text target are expected to change with it. Only successfully persisted edits are appended to `graph.change_log` and the output change logs with actual before/after values. `edit_manifest.json` identifies unchanged versus targeted elements, failed edits remain visible in verification, and exports use the edited SVG. Honest partial artifacts may remain when validation fails, but the case is not marked complete.

## Result contract and status

`parse.status` describes input reading; `case_status` describes task completion. Contract values are auto-mapped for common artifact/evidence/export fields and can be explicitly supplied in `graph.contract_values`. Unresolved required contract fields receive a structured `missing_information` value and block completion. `complete` requires a validated graph, recovered evidence, valid contract mapping, source/export checks, and a readable nonblank preview. Other outcomes are `incomplete`, `blocked`, or `failed` with reasons. Prepared and partially rendered results are intentionally not marked successful.

## Verification and maintenance

Run the synthetic example and negative fixture below before modifying the package:

```sh
python3 run.py --case examples/example_case.json --out /tmp/pathway-example --graph examples/example_graph.json --work-dir /tmp/pathway-work
python3 run.py --case examples/missing_case.json --out /tmp/pathway-missing --work-dir /tmp/pathway-missing-work
```

Check the reported statuses, nonblank preview, five edge encodings, evidence recovery, and membrane intersections. When changing rendering, preserve schema compatibility, deterministic output, source IDs, and existing failure semantics. Add generic rules only; never add hidden-case labels, page numbers, precomputed formal answers, or environment-specific absolute paths.

## Limitations

The tool does not replace biological interpretation, ontology lookup, statistical analysis, or manual review of complex notation. PDF extraction quality depends on the supplied document and available tools. Dense graphs may require explicit coordinates. Office formats and images are not treated as editable SVG sources.
