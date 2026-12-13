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

Evidence accepts `source`, `page`, `row`, `field`, and `quote`; at least one source locator is required. Quotes are checked against text in case JSON, task/source text files, CSV tables, or extracted PDF pages. Whitespace normalization is used only for line-wrap differences. The original quote remains unchanged in output. Source records include supplied path/name, SHA-256 when readable, extraction method, and page count. Case/task versions are retained when present. When source metadata actually supplies a version, the Agent must copy it explicitly to the uniquely resolved `graph.sources` record and/or `evidence.version`; existing evidence fields, including `version` and `visual_review`, are passed through without coercion. Case version is not inferred from source versions.

Source identity retains every declared reference in `declared_refs` without changing the existing `name`, `path`, status, kind, byte, or page meanings. Exact declared references and normalized actual paths take priority. Basename/stem matching is only backward compatibility and must identify one document across the full inventory. Real paths are resolved and deduplicated before aliases, so nested relative paths are not reduced to basenames. A unique unresolved basename becomes an alias of an existing registered document rather than a missing shadow, including when its text status is `empty`; its unreadable or empty status is retained and does not imply quote recovery or review. Missing and ambiguous references remain explicit failures.

For a real CSV/TSV or inline source explicitly named `.csv`/`.tsv`, any `row` or `field` requires `source` and invokes standard-library structured parsing. The first logical record is the header. An integer `row` is a 1-based logical-record index including that header (header is row 1); a string `row` must exactly match one unique first-column identifier. An exact duplicate header field or duplicate string row is ambiguous. Standard quoting, delimiters, and multiline cells are supported. With no field, a quote must occur in one actual cell of the selected record, never across joined columns. Missing/ambiguous rows, fields, or cells and quotes outside the selection fail directly with no full-text fallback; an existing `page` remains restrictive.

Non-tabular text keeps the original page/full-text quote recovery only. Its extra `row`/`field` values are not interpreted as structured locations and the recovery detail explicitly says they were not structurally validated; this is not a general text, JSON, or object-field locator implementation. Graph `version`, `doi`, `citation`, `accession`, and `role` metadata use the same unique source identity resolution, independently of source-list order, and never fan out to multiple files. Missing, ambiguous, or conflicting metadata assignments produce a failed source-metadata verification plus uncertainty and prevent `complete`; they are not silently skipped or guessed.

`entities.json` and `edges.json` retain the evidence attached to each claim. `change_log.json` records generation or individual source edits and reasons, together with an explicit Agent source-to-graph reconciliation note when supplied in `graph.change_log`. Before export, the Agent must compare the actual task and reviewed source excerpts with requested entities, relations, directions, modified states, branches, feedback, zones, aliases, and legend mappings. The runner neither manufactures that review record nor infers omitted biological facts. `sources.json` is an inventory, not a claim that unread files were reviewed.

### Visual sources and Agent-authored observations

PNG, JPEG, and GIF sources are identified from local headers and dimensions rather than decoded as UTF-8 text. Their inventory records retain the original path, bytes, and SHA-256, add `status="visual"`, format and dimensions under `visual`, and leave text/page extraction empty. Conventional input discovery includes these extensions. A malformed or unsupported raster header is `unreadable`; no binary substring is accepted as a recovered text quote. Header identification is not pixel decoding or scientific verification.

When a claim depends on an image or an image-only PDF page, the Agent must actually inspect its pixels with an available image-capable tool. For PDF figures, render the needed page with an available documented tool; do not assume a text layer captures arrows, membrane placement, or graphical relationships. Add `evidence.visual_review` containing `source`, the inspected source's actual `sha256`, `status="reviewed"`, `reviewer="agent"`, a nonempty source-specific `region`, and a nonempty `observation` describing what was seen. A PDF claim additionally requires an explicit, matching one-based parent `page` and integer `visual_review.page` within the parsed page range. Raster page values, when supplied, must be 1. Quote only text actually visible in the inspected source and retain a supplied source version without inferring one.

The runner resolves both the evidence source and review source to the same uniquely identified document, requires the review hash to equal that document's original SHA-256, and checks page bounds and required fields. These checks validate provenance binding, **not** the truth of the Agent's visual or biological interpretation; scientific judgement remains with the Agent and native/LLM review. A missing, malformed, ambiguous, wrong-hash, or wrong-page review fails the affected evidence and prevents `complete`. An unreadable image remains a blocking input problem. Valid partial SVG/PDF/PNG outputs are still retained when evidence validation is incomplete.

Ordinary text and structured CSV/TSV recovery are unchanged. A `visual_review` object cannot make an absent quote in a normal text source valid. When extracted PDF text supports a quote at the cited page, normal text recovery takes precedence. No automatic OCR, whole-source semantic extraction, or inferred visual relationship is performed by this Skill. If actual visual inspection is unavailable, the limitation belongs in `uncertainty` and the case must not be represented as reviewed or complete on that visual evidence.

## Encoding and editable rendering

`legend_encoding.json` maps visual channels to graph data fields. Entity shape and font style encode entity kind; line/terminal encoding maps edge kind. Numeric expression can drive node fill, evidence strength can drive edge width, and an explicit numeric entity field can drive node size only when supplied. Missing values use a disclosed neutral style. Legend entries are generated from this table, never separately hand-authored.

SVG groups are named `background`, `zones`, `edges`, `nodes`, `labels`, and `legend`; every principal mark has an ID and text remains `<text>`. Coordinates are computed before serialization. Fonts use the selected runtime family with generic fallbacks. No raster is embedded in generated pathway SVG.

Node shapes and legend symbols are generated by the same routine from `legend_encoding.json` rather than from separate Unicode approximations. The SVG verifier compares their `data-shape` values with every used entity kind, checks rectangle/ellipse/polygon symbol bounds against the legend panel (including strokes and an 8-unit inset), and checks polygon area and turn signs for convex, nonfolded legend symbols. Hexagon corner insets scale with width up to a 24-unit cap, so the 28-unit legend symbol does not fold over itself; normal-size nodes retain the cap. Native declared `transport` dashes, relation terminals, gene/protein typography, and unique element IDs are also checked. Source SVGs in edit mode are not rewritten to pass these generated-figure checks.

PyMuPDF does not reliably preserve native SVG `stroke-dasharray` during SVG-to-PDF conversion. Its fallback therefore expands declared numeric dash lengths into geometric, editable vector segments on an **in-memory conversion copy only**. The delivered `figure.svg` retains the original curve, ID, endpoints, and native dash attribute. The number of expanded paths/segments is recorded in `export_report.json`. Expansion covers absolute M/L/C/Q/Z paths, lines, polylines and polygons. Both presentation attributes and inline CSS dash declarations are handled; the dash declaration is removed from conversion groups and child segments while other styles remain. Unsupported dash geometry stops that fallback with a recorded failure; it is not silently emitted as a solid line or a successful export.

The same PyMuPDF memory copy addresses two further measured compatibility defects without rewriting the delivered SVG. A local `linearGradient` is flattened only when it is locally defined with one opaque stop and an explicit inline/attribute `#RGB` or `#RRGGBB` stop-color. Gradient inheritance through `href`, non-default `spreadMethod`, ancestor `stop-opacity` declarations, stop-affecting stylesheet rules, and unresolved/conflicting paint URLs are not flattened. Unsupported paint-server expressions make this backend fail rather than silently become black or an approximated multicolor gradient; another available renderer may still handle the original SVG. Plain-number rounded-rectangle radii are capped by the SVG effective-radius limits `min(radius, width/2, height/2)`, including a missing radius inheriting its sibling. Values with units, invalid values, and missing dimensions are not altered. Export provenance records the number of flattened paint references and rounded rectangles affected. Text and font declarations are not changed by these conversions.

## Source-preserving edits

For `mode="edit"`, `base_svg` must identify an original editable SVG. Each edit has `target_id`, an operation (`text`, `attribute`, or `remove`), and a reason/evidence record. The original XML tree and unrelated element IDs are retained. Missing targets block completion. `edit_manifest.json` identifies unchanged versus targeted elements and exports use the edited SVG.

A text edit targets an existing SVG `text` or `tspan` ID, or a group ID with exactly one editable `text` descendant. It replaces the complete text content of that selected text domain, rather than changing a group’s raw text property or deleting neighboring text nodes. `text_target_id` records the selected child when a group was supplied. The original root prefix, inline tails within the selected text domain, comments, nonvisible metadata, unrelated text, geometry, and IDs are handled deliberately: only the selected text domain’s character content is replaced; comments and nonvisible metadata are preserved; geometry and IDs are not changed by this operation. Mixed-run typography is not automatically remapped to a new string: select the precise existing text/tspan when run-specific styling must be retained.

A target with no unique editable text element fails explicitly instead of pretending that outlined paths or raw group text constitute an edited label. Multiple text children require selection of the intended existing text ID. Null is not a replacement value—the schema also permits null for operations such as `remove`—so text/attribute edits require an explicit value (an empty string deliberately clears text). The verifier checks the serialized selected text against the requested value and recognizes intentional changes to the selected text child/descendant IDs without treating them as unrelated changes. Actual before/after values are recorded in the manifest. After the edited SVG is written successfully, successful edits are also appended to the post-edit `graph.change_log` and returned by the normal `change_log` output mapping; unsuccessful writes are not recorded as completed modifications. Inspect `edit_manifest.json` and the resulting PDF/PNG after editing, especially for longer labels and mixed inline typography.

## Result contract and status

The recognized `pdf_preview` contract field resolves to the actual PDF filename; PDF handling precedes generic preview matching, so it cannot return the PNG normally used by `png_preview`.

### Declared file paths and file aliases

Per-field specifications are forwarded through flat mappings, `fields`, `properties`, list-of-field, and supported JSON-string contracts. Clearly file-valued SVG/PDF/PNG fields resolve to their actual generated files; recognized JSON fields resolve to the corresponding existing sidecar for entities, edges, evidence, legend encoding, sources, source discovery, graph layout, aliases, edit records, export reports, or verification. A collection declaration, an `array`/`object` type, or an explicit non-file statement is not turned into a filename. The canonical `artifact`, `evidence`, `parse`, `sources`, and `verification` envelope fields retain their required object/array types; a conflicting file-path request is recorded and prevents a successful validation status rather than replacing the envelope value with a string.

A structured `filename`, `file_name`, `path`, or `file` string with an unambiguous artifact role requests a byte-identical copy of a verified generated artifact. Relative and absolute targets must resolve inside the actual output directory. Nested output directories are allowed, but traversal outside that directory, an empty file, an incompatible suffix/type, or a collision with a different canonical artifact is rejected without overwriting the canonical file. The original `figure.svg`, `figure.pdf`, `figure.png`, and `result.json` remain available. Aliased result and verification files are refreshed after their final content is written. `artifact_aliases.json` (or a noncolliding numbered alternative) records source/target paths, bytes, SHA-256, and failures for explicitly requested aliases; it is not a biological provenance claim.

`graph.contract_values` may supply a truthful additional artifact. For an explicitly structured filename, that value must identify the exact, already-created, nonempty target when its semantics are not automatically inferable. Every automatic or explicit artifact path is checked for a nonempty regular file before final status is computed. Generated outputs must be inside the output directory; designated original-input/reference paths are read-only references and must also identify real files. A generic `provenance_path` is not filled by repurposing the evidence array or inventing a one-size-fits-all JSON file. Unknown file semantics and scalar/path type conflicts remain explicit unresolved or failed conditions.

### Case metadata and biological aliases

`case_version` mirrors the supplied `case.case_version` or legacy `case.version`, consistently with `brief.json`. If neither is supplied, no version is inferred from source documents, source versions, or case identity. Explicit values in `graph.contract_values` remain visible, but non-file identity/version fields are checked against the source literal and JSON type; a conflicting override is a failed validation, not silently rewritten or accepted as complete. File-path declarations continue through the separate artifact checks.

For a compatible non-file `aliases` or recognized entity-alias mapping key, the value is `graph.aliases`, the object mapping biological identifiers/names to supplied synonyms. Automatic mapping does not coerce an incompatible array/scalar declaration or a non-mapping `graph.aliases` to a different data model; an intentional alternate representation must be supplied explicitly and truthfully in `contract_values`. Recognized `entity_aliases...` and `source_files...` file fields resolve to the actual `aliases.json` and `sources.json` sidecars, respectively. These biological entity aliases are distinct from `artifact_aliases.json` and `artifact_aliases` file-copy records; no alias names are invented by ontology lookup.

`parse.status` describes input reading; `case_status` describes task completion. Contract values are auto-mapped for common artifact/evidence/export fields and can be explicitly supplied in `graph.contract_values`. Unresolved required contract fields receive a structured `missing_information` value and block completion. `complete` requires a validated graph, recovered evidence, valid contract mapping, source/export checks, a readable nonblank preview, and valid declared artifact paths. Other outcomes are `incomplete`, `blocked`, or `failed` with reasons. Prepared and partially rendered results are intentionally not marked successful.

## Verification and maintenance

Run the synthetic example and negative fixture below before modifying the package:

```sh
python3 run.py --case examples/example_case.json --out /tmp/pathway-example --graph examples/example_graph.json --work-dir /tmp/pathway-work
python3 run.py --case examples/missing_case.json --out /tmp/pathway-missing --work-dir /tmp/pathway-missing-work
```

Check the reported statuses, nonblank preview, five edge encodings, evidence recovery, and membrane intersections. When changing rendering, preserve schema compatibility, deterministic output, source IDs, and existing failure semantics. Add generic rules only; never add hidden-case labels, page numbers, precomputed formal answers, or environment-specific absolute paths.

## Limitations

The tool does not replace biological interpretation, ontology lookup, statistical analysis, or manual review of complex notation. PDF extraction quality depends on the supplied document and available tools. Dense graphs may require explicit coordinates. Office formats and images are not treated as editable SVG sources.
