# Mechanism-to-graph review rules

This reference guides Agent judgement on the supplied materials. It is not a source of biological facts and must never be used to add a canonical pathway, hidden-case label, or unsupported relation.

## 1. Source-statement ledger

Use a relevant assertion as the unit of review, not an isolated noun. A statement can describe an entity, a relation, a location, a quantitative encoding, or a task constraint. Split a compound sentence when its clauses map to different graph elements; keep one record when several clauses jointly establish one relation and its context.

Each `source_claims` item contains:

- `id`: stable within the case, such as `claim-001`;
- `source`, `page`, `row`, or `field`: an actual locator;
- `quote`: exact text for text evidence, or an exact visible label/caption for visual evidence;
- `disposition`: `represented`, `context_only`, `uncertain`, or `excluded`;
- `entity_ids` and `edge_ids`: links to the current graph, empty arrays when none apply;
- `reason`: mandatory for uncertain and excluded claims, and useful for context-only material;
- optional `statement`: a concise interpretation that does not replace the quote.

Review in both directions. Every represented source statement must map to its visible graph elements, and every graph entity/edge must trace to evidence. `context_only` is appropriate for biological background that should remain identifiable without adding an unsupported mechanism edge. `excluded` requires a task/source-based reason; it is not a convenience for reducing density.

## 2. Entity identity and location

| Material description | Graph treatment |
|---|---|
| Gene/transcript versus encoded protein | Keep source nomenclature and distinguish kinds; a gene label is italic and a protein label upright. Do not infer an expression edge unless stated. |
| Same name used for gene and protein | Use distinct IDs and kinds, retain the source spelling, and disclose ambiguity when the material does not resolve it. |
| Complex versus family | A named physical assembly is `complex`; a family/class is not automatically a complex. Do not invent member composition. |
| Cell type or compartment | Use `cell` or `compartment` as stated; neither is a protein or a generic process node. |
| Modified state or changed location | Use a distinct ID and explicit display label/compartment when the distinction matters to a relation or transport step. Do not create every theoretical state. |
| Transmembrane protein | Set the membrane compartment and `transmembrane=true`; its shape must cross the membrane band. Set `n_terminus` only if supplied. |
| Alias, old name, or species prefix | Retain the task spelling in `name`; place source-provided alternatives in `aliases`. Never silently substitute a preferred name. |

The standard zones are extracellular, membrane, cytoplasm, and nucleus. Use a custom zone only when the material requires another compartment and the task permits it. Unsupported empty zones may remain as layout context with an explanation; they must not imply a mechanism.

## 3. Relation semantics and direction

| Evidence in the material | Encoding and required review |
|---|---|
| Promotes, activates, is required for downstream activity | `activate`, regulator/upstream entity to affected/downstream entity. Correlation alone is not activation. |
| Inhibits, suppresses, blocks | `inhibit`, regulator to target; the visible terminal is a tee. Distinguish target inhibition from reduced expression elsewhere. |
| Binds, physically associates, forms an assembly | `bind`, between the stated participants. Do not automatically connect every member of a complex to every other member. |
| Phosphorylates, ubiquitinates, acetylates, or another stated covalent modification | `modify`, enzyme/regulator to substrate, with the exact modification in `label` when known. Do not convert modification to generic activation unless a separate effect is stated. |
| Translocates, imports, exports, moves between compartments | `transport`, from the source-location/state entity to the destination-location/state entity. Both entities require source support. |
| Recruitment | Use `bind` when only association/recruitment into a complex is stated; use `transport` only when movement between defined locations is stated. Otherwise mark uncertain. |
| Feedback or crosstalk | Include only stated relations. Set `feedback=true` for a downstream-to-upstream regulatory loop; preserve its actual sign and direction. |
| Ambiguous direction or mechanism | Keep the claim in `uncertainty` and use an `uncertain` ledger disposition; do not select the more familiar direction. |

A relation's `evidence` must support its endpoints, kind, direction, and any label. A quote that merely mentions two entities does not support an interaction between them. Separate parallel branches and convergence points into their own ledger rows so they cannot disappear behind the main cascade.

## 4. Topology and layout review

The automatic layout assigns non-feedback flow ranks, orders entities within each zone, wraps dense non-membrane zones into rows, and expands zone heights. Explicit coordinates remain an escape hatch. The algorithm arranges reviewed graph semantics; it does not decide whether the semantics are correct.

Inspect the rendered figure for:

1. receptor/extracellular/cytoplasmic/nuclear order and membrane intersections;
2. left-to-right order within a row and readable transitions between rows;
3. all parallel branches, convergence points, feedback loops, and transport endpoints;
4. unintended arrow crossings, arrow/tee orientation, obscured terminals, node overlap, and clipped labels;
5. adequate separation of feedback routes from the main cascade;
6. identical names or colors that could conflate distinct states or kinds.

If an automatic row break disrupts a mechanism, provide explicit coordinates for the affected zone and rerun. Do not shrink labels, remove a required branch, or allow unbounded canvas expansion merely to avoid review.

## 5. Text and visual provenance

Text evidence is preferred whenever the source states the claim in machine-readable text. Quote exactly; whitespace normalization is only for extraction line wrapping. Preserve source version, DOI/accession, and page/row/field when supplied.

Use visual evidence only after opening the actual rendered page or source figure. Record `evidence_type="visual"`, the original source and page, an exact visible label or caption as `quote`, and a specific `observation` describing the visible topology or relation. `visual_review` identifies the inspected page image, `status="checked"`, the Agent reviewer, and concrete notes. The software validates the presence of these fields; it does not certify that the visual interpretation is biologically correct.

Do not convert an uninspected image into visual evidence, use OCR coincidence as proof of a visible mechanism, or cite a text sentence that does not contain the claimed quote. If text and figure conflict, retain the conflict in `uncertainty` rather than silently selecting one.

## 6. Review records and final audit

`review.source_coverage.reviewed_ids` must equal the current source-claim IDs when its status is `checked`. `review.direction_and_semantics.reviewed_ids` must equal the current edge IDs when checked. Update these lists after every graph revision; stale checked records are invalid.

After export, inspect `figure.png` and the layered `figure.svg`. Record the inspected artifact and specific observations under `review.visual`. Check represented and excluded claims, unsupported additions, legend/data agreement, editable text and groups, PDF/PNG readability, and every original output-contract field. A visual review cannot justify changing a source-supported mechanism to a more familiar one.

`warn` marks missing advisory review records or legacy ledger omissions; explicit broken links, unreadable evidence, invalid geometry, and false checked records are failures. Warnings still require resolution or a concrete limitation in the final result. Missing material, unreadable input, unsupported interpretation, rendering failure, and runtime failure are distinct outcomes.
