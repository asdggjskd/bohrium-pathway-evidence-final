# pathway-evidence v14: visual evidence and source review

`pathway-v14-visual` identifies this snapshot. The public entry is [outputs/SKILL.md](outputs/SKILL.md); operating details and limitations are in [outputs/METHOD.md](outputs/METHOD.md).

## Audited snapshot

The exact CLI dry-run ZIP supplies 22 text resources, copied byte-for-byte at the repository root, `outputs/`, `results/`, and `skills/pathway-evidence/`. With this README and [publication.json](publication.json), the payload is exactly 90 files. The index records every resource SHA-256/Git blob identity, the audit identity, and the checked local reports.

```text
bundle SHA-256: 0d2c2bd12fe40539332c975d0bb43a2ea08d3c544ae744be39eb5b5c887c3a07
```

Actual bundle provenance is `toolchain=@paper2arm/playground-cli 0.1.61`, `cli_name=playground-cli`, `cli_version=0.1.61`, `model=unknown`, `model_source=fallback`, `harness=harbor-lbg`, and `harness_source=fallback`. These are CLI metadata, not inferred model identities, submission evidence, or scoring results.

## v14 behavior and review boundaries

- The Agent authors a source-bound graph from the supplied scientific material. Supplied source versions are copied explicitly to `graph.sources` and/or `evidence.version`; absent versions are not invented. Before export, the Agent manually reconciles requested entities, relations, directions, states, branches, feedback, zones, aliases, and legend mappings against the task and reviewed excerpts, recording the actual review in `graph.change_log`.
- PNG, JPEG, and GIF inputs are recognized from local headers and dimensions, not decoded as UTF-8 text. Header recognition is not pixel interpretation. For claims depending on an actual image or image-only PDF page, the Agent must inspect the pixels (rendering only needed PDF pages) and author `evidence.visual_review` with the resolved source, its actual SHA-256, region, observation, `status="reviewed"`, `reviewer="agent"`, and a matching PDF page.
- Ordinary text, structured CSV/TSV, and extracted-PDF quote verification still applies. The runner checks visual-review provenance binding and page/hash constraints; it does **not** machine-verify the Agent's visual interpretation or biological correctness. Missing actual inspection cannot be represented as reviewed or complete, and no automatic whole-source OCR or inferred visual relation is used.

## Checked local validation

At preparation time the saved reports were loaded and checked: visual controls **53/53**, regression replay **143/143**, metadata controls **31/31**, and source-edit controls **5 cases/145 assertions** (all expected cases and assertions passed). Report paths and hashes are in `publication.json`; test outputs and reports are not part of the public payload.

These are synthetic-only software controls, not formal/hidden-case answers, biological findings, an official score, or a GitHub bonus award. No claim is made that the old 141-check suite was recovered or rerun as such, and no recovered-old-141 or score claim is implied. The public payload contains no runtime traces, logs, generated images, credentials, or test outputs.

## Synthetic example

From `outputs/` in this snapshot:

```sh
python3 run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```

The Skill uses supplied runtime files rather than this repository or an external model service. This standalone source snapshot does not show that a Skill was globally installed, formally submitted, or awarded a score.
