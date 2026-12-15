# Synthetic controls

These files are **marked software fixtures**, not official cases, prepared answers, biological reference material, or benchmark results. The statements exist only to exercise interface, evidence, review, layout, and rendering behavior.

Run from the package root:

```sh
python3 run.py --case examples/example_case.json --out /tmp/pathway-example --graph examples/example_graph.json --work-dir /tmp/pathway-example-work
python3 run.py --case examples/missing_case.json --out /tmp/pathway-missing --work-dir /tmp/pathway-missing-work
python3 scripts/selfcheck.py --out /tmp/pathway-selfcheck
```

Expected behavior:

- `example_case.json` supplies all required contract fields; `example_graph.json` covers five relation kinds, two locations, feedback, a transmembrane receptor, and a complete source-statement ledger. With a renderer installed it produces editable SVG and real PDF/PNG. Its packaged `review.visual` remains `pending` until the newly generated image is actually inspected.
- `topology_case.json` and `topology_graph.json` deliberately provide entities out of pathway order and enough cytoplasmic nodes to exercise flow ranking and adaptive rows. The source and relations are synthetic labels, not biological claims.
- `missing_case.json` lacks `case_id` and `output_contract`; it must return `case_status=blocked` and structured `missing_information`, without `figure.svg`.
- `selfcheck.py` also runs the topology control twice, compares deterministic SVG/layout output, and creates an intentionally broken ledger reference that must fail validation. It returns nonzero when an expectation fails and writes a machine-readable report.
- `review.visual=pending` is an explicit warning, not a fabricated inspection. A user or Agent must inspect the newly rendered PNG and record concrete observations before changing it to `checked`.

For source-preserving edits, use an authorized small SVG as `base_svg` and target actual element IDs. No editable source or binary preview is bundled with the Skill.
