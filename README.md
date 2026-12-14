# pathway-evidence v16: PDF contract release

`pathway-v16-pdf-contract` identifies this source snapshot. The clear public entry is **[outputs/SKILL.md](outputs/SKILL.md)**. The repository-root copy is only a review convenience; `GITHUB_URL.txt` continues to name `outputs/SKILL.md` as the entry.

## Exact package and payload

- Final package: `bohrium/bundles/pathway-v16-pdf-contract.zip`
- Bundle SHA-256: `77484ca5b80a6a285e07d05fd6708c7fe37378fa3478736e19b9e0e75a283485`
- Bundle size: `659361` bytes
- Trace: `bohrium/traces/trace_v16_pdf_contract.jsonl`
- Trace SHA-256: `a2233d64f28cb654c8e6d4c329829b0b000d94735ce73e34c6c9b6386f5c4e1c`; `54124` bytes; `48` valid JSONL records

The successful final audit is `bohrium/reviews/controls-v16/resource-audit-final.json`. Exactly 21 candidate resources are mirrored byte-for-byte at the repository root and in `outputs/`, `results/`, and `skills/pathway-evidence/`. With this README and `PUBLICATION.json`, the public payload is exactly **86 files**.

## Historical baseline and bounded delta

The historical baseline is **attempt 153285, score 69.3333**. The previous v15 source-edit candidate received **55/100** in attempt 161826; that result does not identify a code-level cause. The **v16 official score has not yet been obtained**; no v16 attempt, score, or award is asserted here.

There are exactly two delta files: `GITHUB_URL.txt`, `run.py`. The other **19 resources are unchanged** from the historical baseline, including `SKILL.md`, `METHOD.md`, `lib/source_edit.py`, `lib/export.py`, and `lib/svg.py`. `run.py` has exactly two added lines and no removed lines: `pdf_preview` is handled before the generic PNG preview branch. `PUBLICATION.json` records the actual resource hashes and validation evidence.

## v16 contract and regression evidence

- Isolated frozen-v5 versus v16 A/B: **33/33** checks passed. v5 returned `figure.png` for `pdf_preview`; v16 returns `figure.pdf` when that real export exists and structured `missing_information` otherwise. PNG and unrelated mappings are unchanged.
- The first regression auditor preserved an overstrict failure at **23/24**: complete result JSON differed only in measured `runtime_seconds` and two machine-specific local source paths. The corrected comparison excludes only those documented fields and passes **24/24**; both reports are retained.
- Representative creation is **complete** with real SVG/PDF/PNG outputs; the missing-input case is **blocked/partial** and emits no placeholder figure.
- Creation SVG and PNG are byte-identical to the v5 baseline. PDF and PNG decode successfully; PDF byte identity is not claimed.

Synthetic controls do **not** prove biological correctness and do **not** predict official scores. This source snapshot does not establish global Skill installation, formal submission, or public accessibility. Public accessibility, if separately verified later, does **not** establish a GitHub bonus award. No award is claimed.

## Local example

From `outputs/` in this snapshot:

```sh
python3 run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```
