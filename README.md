# pathway-evidence v15: source-edit release

`pathway-v15-source-edit` identifies this source snapshot. The clear public entry is **[outputs/SKILL.md](outputs/SKILL.md)**. The repository-root copy is only a review convenience; `GITHUB_URL.txt` continues to name `outputs/SKILL.md` as the entry.

## Exact package and payload

- Final package: `bohrium/bundles/pathway-v15-source-edit.zip`
- Bundle SHA-256: `4060084bdc517348f9ff9039bf395e5e7f57bb33c55208a8b3fc282fd0090f51`
- Bundle size: `678360` bytes
- Trace: `bohrium/traces/trace_v15_source_edit.jsonl`
- Trace SHA-256: `27f47f5652057b3520ea5fedf0a7bd410b4795179dbd2bf96cc1f9b65583ea7f`; `48736` bytes; `42` valid JSONL records

The successful final audit is `bohrium/reviews/controls-v15/resource-audit-final.json`. The separate preserved FAILED two-mirror dry-run `resource-audit.json` is not accepted. Exactly 21 candidate resources, with no `lib/contracts.py`, are mirrored byte-for-byte at the repository root and in `outputs/`, `results/`, and `skills/pathway-evidence/`. With this README and `PUBLICATION.json`, the public payload is exactly **86 files**.

## Historical baseline and bounded delta

The historical baseline is **attempt 153285, score 69.3333**. The **v15 official score has not yet been obtained**; no v15 attempt, score, or award is asserted here.

There are exactly six delta files: `GITHUB_URL.txt`, `METHOD.md`, `SKILL.md`, `lib/export.py`, `lib/source_edit.py`, `run.py`. The other **15 resources are unchanged** from the historical baseline. `PUBLICATION.json` records the actual local resource hashes, tree identity, report hashes, and validation evidence.

## v15 source-edit evidence

- BEFORE: **102 passed / 55 failed** assertions (157 total).
- Intermediate AFTER: **157/157** program assertions passed, but direct Agent PNG inspection exposed solid-black target ellipses and illegible edited labels. That intermediate state was not accepted for release.
- FINAL: **167/167** assertions passed, with direct Agent PNG inspection of the final rich and single-group outputs recording visible edited labels and light ellipse fills. These observations are recorded in `bohrium/reviews/controls-v15/visual-inspection.json`; the images and test outputs are not public payload files.
- Original creation: the saved example is **complete** with real SVG/PDF/PNG outputs; the missing-input case is **blocked** and emits no placeholder figure.
- Unsupported two-stop paint: the case is **blocked**, the export report explicitly rejects the two-stop PyMuPDF paint semantics, and no fake PDF/PNG exports are produced.

Synthetic controls do **not** prove biological correctness and do **not** predict official scores. This source snapshot does not establish global Skill installation, formal submission, or public accessibility. Public accessibility, if separately verified later, does **not** establish a GitHub bonus award. No award is claimed.

## Local example

From `outputs/` in this snapshot:

```sh
python3 run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```
