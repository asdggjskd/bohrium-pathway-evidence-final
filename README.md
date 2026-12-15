# pathway-evidence v17: mechanism-review release

Public tag: `pathway-v17-mechanism-review`  
Entry for Skill installation: `outputs/SKILL.md`

- Candidate: `bohrium/mechanism-v17/pathway-evidence`
- Package: `bohrium/bundles/pathway-v17-mechanism-review.zip`
- Bundle SHA-256: `82c4aa46e3577d033ca5e5320c26c3c7980d52f229a3afeb90c398c324fdd7b9`
- Bundle size: `913398` bytes
- Trace: `bohrium/traces/trace_v17_mechanism_review.jsonl`
- Trace SHA-256: `3bab7985f4f72b8f04d21168bc0eb1d0629dec462172ff850856b17e65c39f71`; 56 records
- Final audit: `bohrium/reviews/controls-v17/resource-audit-final.json`

Exactly **26 UTF-8 text resources** are mirrored byte-for-byte at the repository root and in `outputs/`, `results/`, and `skills/pathway-evidence/`. With this README and `PUBLICATION.json`, the public payload is exactly **106 files**. The resource total is 206686 bytes; the package has 92 ZIP entries and passed CRC, duplicate, unsafe-path, symlink, and three-mirror identity checks.

## Scientific-workflow changes

- A `source_claims` ledger now records each supplied-material statement before graph construction. Claims use `represented`, `context_only`, `uncertain`, or `excluded` dispositions and link to evidence, entities, and relations; graph/source reconciliation runs in both directions.
- Evidence supports text and visual provenance. Image/PDF observations require an actual source/page/quote/observation record and explicit checked visual review; structural checks do not certify biology.
- The layout reconstructs branch-priority topological order, uses adaptive rows and compartment heights, and routes cross-row feedback around the perimeter. The dense synthetic control contains 13 entities, 13 relations, two parallel branches, feedback, transport, and two nuclear targets.
- The validated comment-safe source editor and restricted one-stop-gradient PyMuPDF export fix are retained. Missing or unsupported inputs fail closed rather than producing false success.

## Measured controls

- Final synthetic self-check: **30/30 passed**, including deterministic repeat runs, missing input, broken ledger references, and visual-provenance structure.
- Source-edit replay: **167/167 assertions**, five expected case outcomes, unchanged inputs and candidate resources. Direct PNG inspection found `Gene Beta` and `Protein Beta` visible; the three negative cases rejected as expected.
- Same-input frozen-v5 layout A/B: both runs completed. The baseline canvas was 1872×1100; the candidate was 1440×1131.8525798525798, with contiguous branch ordering and separated feedback on this fixture. This is not an official quality score.
- Reviewed dense result: `complete`, 13 entities/13 relations, zero failed checks and zero warnings. Its reviewed SVG remained byte-identical after final export integration.

The historical baseline is attempt **153285, score 69.3333**. Previous v15 and v16 attempts scored **55** and **63**; package-level results do not identify module-level causes. **No v17 official attempt, score, or GitHub-credit award is asserted in this publication.** Anonymous accessibility will be verified separately after the guarded write; it does not itself prove an awarded bonus or biological correctness.
