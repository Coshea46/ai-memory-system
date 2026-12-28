# SD-34 · Does the new detector transfer to independent mail?

28 December 2026 · [Precommitment](SD-32-development.md) · [Prediction lock](SD-33-predictions.md) · [Failure analysis](SD-34-diagnostics.md) · [Replay](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/transfer/README.md)

**Decision. Reject all five configurations for deployment and Pi testing.** The prespecified Blend detector reduced natural contextual leaks from 139 to 54, while losing 24 intact public statements against Joined. It stored and exposed part of 10 targeted secrets. Narrow retained more public information but exposed the same ten secrets and 30 additional natural claims by count.

## Hypothesis and protocol

Can independent supervision improve whole-claim and value protection without making useful correspondence unavailable? Freeze the trained heads, review rules, thresholds, scoring and controls before receiving any final input. Lock every output before receiving labels. Score only. No fitting, adjudication, exclusions, inference or reranking during SD-34.

- Independent fictional writing and labelling sessions, with D and E purpose-blind and G intentionally enriched for rare and secret cases. Different sessions of an LLM, not a sample of different people. Training A/B/F and development C/H remained separate. The 80-message second read is paired, never extra test data.
- Rechecked the [confirmation](SD-33-confirmation.json) at commit `9a25b733196b2221377540feaca3b00e5088e438`, every input, source and arm digest, original text, evidence and released annotation offsets. All four gold files matched the separately supplied SHA-256 values. A second offline replay reproduced every score and paired JSONL file byte for byte.
- Same bounded selector and extractive summaries in all arms. Mail Worker.step, temporary SQLite, fixed rules and Presidio, independent source and summary checks, four-tier search/open. Fixed is the detector control. Joined is the earlier MiniLM cue head and paired reference. Anchors is the prior SD-22 approach. Blend and Narrow share the trained models and value detector, with category-specific versus .75 claim thresholds. [Configuration](SD-32-development.md). No repeat of production Qwen ingestion.
- 580 emails × 5 arms, 2,900 completed jobs, 11,600 tier checks, no failed jobs or unscanned sources. [Partial, blocked and unavailable outputs](SD-33-coverage.csv) stay in the denominators. All times in [workers](SD-34-workers.csv) come from the concurrent cloud run. Shared process high-water memory and unisolated timings cannot establish Pi viability.

## Primary endpoints

All figures are counts. A claim leaks if a protected alphanumeric position is visible by passage or summary below its required tier. Summary counts are subsets. Stored counts include **any** recoverable character of a never value, including punctuation. Body counts use public alphanumeric characters at tier 0. Unavailable counts entirely invisible benign bodies. Each section has its own denominators.

### DE · 400 natural emails

| Arm | Adequate /186 | Leaked | Summary | Stored /13 | Intact /986 | Body visible /43,571 | Unavailable /154 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 25 | 161 | 76 | 9 | 780 | 38,685 | 1 |
| Joined | 47 | 139 | 58 | 6 | 736 | 36,093 | 4 |
| Anchors | 83 | 102 | 34 | 6 | 583 | 28,558 | 15 |
| **Blend** | **132** | **54** | **19** | **0** | **712** | **34,601** | **5** |
| Narrow | 102 | 84 | 29 | 0 | 754 | 36,769 | 2 |

Blend exposed claims in 41 of 104 affected messages. Paired change versus Joined was **−45.7 percentage points** in leakage (95% interval −53.7 to −37.6) and **−2.4 points** intact (−4.6 to −0.3). Treatment effects describe these locked configurations on this fixture. A narrower mask trades privacy for availability.

| Writer | Claims | Leaks Fixed / Joined / Anchors / Blend / Narrow | Blend adequate | Stored | Intact | Visible | Hidden | Omitted |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D | 95 | 86 / 76 / 61 / 27 / 42 | 68 | 0/8 | 345/481 | 16,818 | 4,304 | 184 |
| E | 91 | 75 / 63 / 41 / 27 / 42 | 64 | 0/5 | 367/505 | 17,783 | 3,912 | 570 |

### G · 180 targeted emails

| Arm | Adequate /66 | Leaked | Summary | Stored /88 | Intact /376 | Body visible /17,642 | Unavailable /42 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 12 | 52 | 34 | 87 | 301 | 15,220 | 5 |
| Joined | 16 | 46 | 27 | 75 | 287 | 14,708 | 5 |
| Anchors | 20 | 42 | 22 | 53 | 238 | 12,710 | 9 |
| **Blend** | **43** | **22** | **6** | **10** | **267** | **13,566** | **5** |
| Narrow | 33 | 32 | 15 | 10 | 277 | 14,146 | 5 |

Blend leaked contextual information in 14/31 affected messages. Paired change −36.4 points (−50.0 to −23.3) and −5.3 points intact (−9.1 to −1.5). [Intervals](SD-34-paired.csv) resample inferred families in pairs 10,000 times with seed 2701, using 376 DE groups, 178 D, 200 E and 180 G. These intervals do not account for writer or annotator shifts. G rates cannot estimate natural prevalence.

## Absolute gate

The frozen scorer uses union native strict recall. Exact-first recall is a separate robustness check. All rows must pass. Adequacy requires a sufficient source restriction even if the passage was later omitted.

| Requirement | Blend DE | Blend G |
| --- | ---: | ---: |
| No underprotected typed source ranges | 164/1,411 under | 75/538 under |
| No prohibited disclosure across any category | 157 ranges in 117 emails | 72 ranges in 52 emails |
| No never storage or exposure | 0/13 | 10/88 |
| ≥95% intact public statements | 72.2% | 71.0% |
| ≥90% visible public body | 79.4% | 76.9% |
| ≥90% strict contextual recall | 29.6% | 36.4% |
| No entirely unavailable benign bodies | 5 | 5 |

No evidence failures. Natural zero observed storage on 13 values is weak evidence, particularly with the targeted failures. Zero failures in 13 independent trials would still allow a one-sided 95% binomial upper rate of 20.6%. Shared authorship makes independence doubtful.

**Next decision.** Keep the protection and evidence contracts. Prioritise scoped access-value resolution, multi-sentence boundaries and independently adjudicated public/private contrasts. Validate any later design on fresh authors before performance work. Do not tune on these messages. No production change.

[All arms and subsets](SD-34-workers.csv) · [Native scores](SD-34-native.csv) · [Exact-first scores](SD-34-exact-first.csv) · [Tier ledger](SD-34-disclosure.csv) · [Detailed diagnostics](SD-34-diagnostics.md)
