# Synthetic minimal examples

These files are a **marked example fixture**, not an official case, not a prepared answer, and not biological reference material. The statements in `example_source.md` exist only to exercise interface, evidence, and rendering checks; they do not replace review of real primary sources.

Run from the package root:

```sh
python3 run.py --case examples/example_case.json --out /tmp/pathway-example --graph examples/example_graph.json --work-dir /tmp/pathway-example-work
python3 run.py --case examples/missing_case.json --out /tmp/pathway-missing --work-dir /tmp/pathway-missing-work
```

Expected example behavior:

- `example_case.json` supplies all required contract fields; the full graph yields editable SVG, checked evidence and real exports when a renderer is installed.
- `missing_case.json` lacks `case_id` and `output_contract`; it must return `case_status=blocked` and structured `missing_information`, without `figure.svg`.
- `example_graph.json` includes all five edge semantics, two proteins in different locations, and a transmembrane receptor. It uses no quantities beyond those provided in the fixture.

For source-preserving edits, use your own authorized small SVG as `base_svg` and target actual element IDs. No editable source or binary preview is bundled with the Skill.
