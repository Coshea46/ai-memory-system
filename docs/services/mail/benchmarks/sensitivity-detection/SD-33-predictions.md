# SD-33 · Independent confirmation, prediction lock

28 December 2026 · [Pre-input freeze](SD-32-development.md) · [Confirmation digest index](SD-33-confirmation.json) · [Job and tier counts](SD-33-coverage.csv) · [Split diagnostics](SD-33-splits.json)

**Decision. Lock all predictions before releasing labels.** Every one of the 580 released fictional messages ran in all five frozen configurations. No annotation access, exclusions, transport adjustments, fitting, threshold selection or scoring. These results establish coverage only. They say nothing yet about how many sensitive claims or secrets survived filtering.

## Receipts

[Commit used for inference](https://github.com/Coshea46/ai-memory-system/commit/68efd6460029ca494a59a1b8910602339d7621bf). The offline worker verified the code, fitted weights, base assets, package versions, taxonomy and cutoffs against the frozen manifest before each batch. Prediction files remain outside Git. Each lock binds the exact original file, all parsed sources and five complete worker output files. Digests are SHA-256 over file bytes.

| File | Digest |
| --- | --- |
| Frozen SD-32 manifest | `76e3635c237e0967d8fef0debc46712567102228720671d3fa0513038d88b7ff` |
| [D, natural, 200](SD-33-D.lock) | `1d3534b52c713606a05556b9d1f0bd96acc7e10bea0a9300bf7da0d6cb7d4bff` |
| [E, natural, 200](SD-33-E.lock) | `c5e226427bfec5627c78286ed04a7ab6258daa5e5c15bddd5837ff37490597c9` |
| [G, targeted, 180](SD-33-G.lock) | `55433450a750b8822dbee0a3c6679905b6deade1bba7cb7c84e3878ea3690dd5` |
| Confirmation index | `876bf634f1d7c53b29bda1031eb49254e6f7d37a1537abcbe5eb91a54f2a4015` |
| Full archive | `dce956d844bf04a62b00558c5728be4b24adacccb4e2de4209dec119a7b58e81` |

## Protocol and validation

Used the exact SD-32 predict entry point on the CPU cloud host. At most two concurrent processes. Temporary SQLite per job, Mail Worker.step, bounded extractive selection and summaries, independent source and summary sensitivity checks, fixed Presidio and hard rules, evidence propagation, index and four-tier retrieval. No production data, Pi, Precision, deployment or production changes. No latency comparison across concurrent batches.

Verified release manifests and coordinator digests, unique IDs, raw field round trips, MIME, source order and Unicode character mapping. Zero-based half-open offsets. Sender name and address each map to their own interval in the composite parsed sender. Rechecked all 15 output digests, input order, predicted offsets and quotes, summary evidence and agreement of stored tier views with the renderer and actual opens. The original worker records include proposals, accepted spans, source retention and actual filtered content. The separate tier export preserves absence of output explicitly.

## Job outcomes

All 2,900 jobs completed. Zero failed jobs and zero unscanned sources. Each arm completed 200 D, 200 E and 180 G jobs and 2,320 tier checks. The table counts jobs per arm, except the last two columns which count job–tier pairs separately at each tier. Partial revision and partial summary flags can coincide. A partial summary can still contain usable statements.

| Deck | Arm | Complete | Partial revision | Partial summary | No summary | No visible output T0/1/2/3 | No body excerpt T0/1/2/3 |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| D + E | Fixed | 400 | 0 | 14 | 0 | 1/1/0/0 | 12/12/12/0 |
| D + E | Joined | 400 | 0 | 18 | 0 | 2/2/0/0 | 15/15/13/0 |
| D + E | Anchors | 400 | 3 | 154 | 5 | 6/5/0/0 | 38/38/32/14 |
| D + E | Blend | 400 | 0 | 33 | 0 | 9/9/0/0 | 15/15/15/0 |
| D + E | Narrow | 400 | 0 | 33 | 0 | 8/8/0/0 | 15/15/15/0 |
| G | Fixed | 180 | 0 | 14 | 4 | 1/1/0/0 | 15/15/15/0 |
| G | Joined | 180 | 3 | 33 | 7 | 1/1/0/0 | 18/18/18/3 |
| G | Anchors | 180 | 3 | 102 | 10 | 2/2/0/0 | 23/23/23/8 |
| G | Blend | 180 | 1 | 113 | 5 | 3/3/0/0 | 16/16/16/1 |
| G | Narrow | 180 | 1 | 113 | 5 | 1/1/0/0 | 16/16/16/1 |

Across 11,600 checks, 34 tier-0 and 33 tier-1 views had no renderable output. Every job exposed some content at tier 2 and tier 3, which may be metadata alone. No body excerpt remained at tier 3 in 27 jobs. There were 11 blocked sources. In 35 cases search did not return a hit despite a nonempty view. The frozen harness used a reference from another tier and opened it under the target grant. These are separate opens, with the misses recorded. No visible output does not establish privacy success.

## Independence diagnostics

D, E and G are separate no-history sessions of the same LLM. Preserve all messages and report each writer separately. Assign split final, writer-D, writer-E or writer-G and deck natural or secret in a sidecar outside the inference path. Inferred groups use the SD-32 sender, normalized thread and lexical body rules. D has 178 groups, E 200 and G 180. The cross-session diagnostic has 556 components. Group links are inferred from observable fields.

The raw-only check found zero exact normalized body repeats or strict word-trigram flags involving final messages. The broader screen records matching sender, digit-normalized subject, character 5-gram Jaccard ≥ .20 or MiniLM body cosine ≥ .63. Training and development matches below refer to different final IDs. A subject collision alone qualifies. A flagged pair can satisfy multiple criteria.

| Comparison | Pairs checked | Flagged pairs | Final IDs D / E / G |
| --- | ---: | ---: | --- |
| Eligible training | 595,080 | 24 | 8 / 8 / 7 |
| Development | 185,600 | 8 | 3 / 3 / 0 |
| Quarantined training | 8,120 | 0 | 0 / 0 / 0 |
| Within final writer | 55,910 | 27 | 41 / 0 / 2 |
| Across final writers | 112,000 | 5 | 5 / 4 / 1 |

Retain these flags for sensitivity analysis after label release. They do not prove duplication. Keep original full-deck denominators and the frozen scoring rules. No selection or tuning on these records.
