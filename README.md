# pathway-evidence v18: layout-isolation release

Public tag: `pathway-v18-layout-isolation`  
Entry for Skill installation: `outputs/SKILL.md`

- Candidate: `bohrium/layout-v18/pathway-evidence`
- Package: `bohrium/bundles/pathway-v18-layout-isolation.zip`
- Bundle SHA-256: `052a1cbc6e8763e84098e2f2aa609db7ea4ea1d20f207a805919c67cc9239d05`
- Bundle size: `720793` bytes
- Trace: `bohrium/traces/trace_v18_layout_isolation.jsonl`
- Trace SHA-256: `dfe7da96186b6d1468a5adb5714356d0a8b758233ffde021d17180a5bf6a8081`; 60 records
- Final audit: `bohrium/reviews/controls-v18/resource-audit-final.json`

Exactly **21 UTF-8 text resources** are mirrored byte-for-byte at the repository root and in `outputs/`, `results/`, and `skills/pathway-evidence/`. With this README and `PUBLICATION.json`, the public payload is exactly **86 files**. The resource total is 140574 bytes; the package has 77 ZIP entries and passed CRC, duplicate, unsafe-path, symlink, and three-mirror identity checks.

## Isolation design

The candidate was extracted afresh from frozen attempt-153285 resources. Only `lib/svg.py` and `GITHUB_URL.txt` differ from that package; the other **19 resources are byte-identical**. The ported layout uses branch-priority topological ordering, adaptive rows and compartment heights, and perimeter feedback routing. The v17 `source_claims` workflow, schema changes, source editor, export changes, documentation changes, examples, and self-check resources are not inherited. This isolates deterministic layout from the Agent workflow without adding model requests.

## Measured controls

- Final audit: **22/22 checks passed**. The ordinary example is `complete` with 8 entities/8 relations and zero failed checks; the dense example is `complete` with 13 entities/13 relations and zero failed checks; missing input remains `blocked/partial`.
- The dense result contains no `source_claims` or `review` workflow fields. Its SVG is byte-identical to the directly reviewed v17 dense SVG and to a repeated v18 run: `3644cba85ce0f5bc4b9635770b1b1f112b7aeffc267120d394955c4de2a01941`.
- Direct PNG inspection found contiguous branches, distinguishable feedback and transport, visible nuclear targets, and no observed node overlap or clipped label. These are synthetic software/layout observations, not biological certification or an official quality score.

The historical baseline is attempt **153285, score 69.3333**. Previous v15, v16, and v17 attempts scored **55**, **63**, and **58.6667**; package-level results do not identify module-level causes. **No v18 official attempt, score, or GitHub-credit award is asserted in this publication.** Anonymous accessibility will be verified separately after the guarded write and does not itself prove an awarded bonus.
