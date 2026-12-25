# SD-05 · GLiNER2.5 descriptions and thresholds

25 December 2026 · [Original comparison](SD-03-zero-shot.md) · [Expanded descriptions](../../../../../services/mail/benchmarks/sensitivity-detection/calibration/expanded.json) · [Runner](../../../../../services/mail/benchmarks/sensitivity-detection/calibration/tune.py)

**Question.** Are missing restrictions recoverable from lower-confidence candidates? Can more specific descriptions recover full claims without concealing ordinary references?

## Protocol

Keep the pinned English Base and Small checkpoints, two CPU threads, the SD-03 Qwen ranked selector, independent source and summary scans, fixed rules, Presidio and publication logic. Compute Qwen selections once and bind them to a digest of the complete parsed sources. Use the same ranked selections in all arms. Each encoder call is live. Exclude selector replay from timing.

Verify the installed [gliner2 2.2.2](https://pypi.org/project/gliner2/2.2.2/) source. The entity schema maps strings to descriptions. The processor places them alongside label names in the encoder input. These examples are plain text inside descriptions. The interface does not request a generated JSON answer. Dict-valued entries also support per-label threshold metadata. The boundary decoder supports abstention and proposal limits upstream of the returned list. A missing low-confidence span does not prove the absence of an internal score.

Preserve label names and order. Compare the original dictionary with a longer version that gives each label a concrete example. Request overlapping character ranges, verbatim text and confidence. Reject any ungrounded slice, invalid score or transformed record above 512 tokens. Pass every candidate through Mail's unique-quote checks. The confidence values are model scores without a probability calibration guarantee.

Use 14 development messages with 47 spans across all categories. Eight come from development families and six supply sparse labels and near-neighbours. For each checkpoint and dictionary, decode development sources at 0.10. Filter those returned confidences at 0.10 intervals through 0.60. Maximise strict model-only F2 by category, weighting recall. Break ties by proximity to 0.30, then prefer the higher threshold. Do not change a threshold if every setting misses the target. Freeze both checkpoint configurations before loading the evaluation messages.

The separate ten-message challenge contains 23 labels, all 19 categories, one wholly benign message and two versions of the same medical statement with different source lengths. The repeated pair counts twice for description, so these are nine independent content groups at most. None of the previous screen or confirmation outcomes entered threshold fitting. Run native decoding at the original, fitted and expanded settings, including an extra expanded 0.10 diagnostic. No per-label policy decisions are delegated to the decoder.

## Results

**Reject all ten configurations.** Both access values survived storage under every setting. Fewer spurious entities improved strict precision for Base. That gain did not prevent a single additional disclosure.

### Development

| Model and descriptions | 0.10 exact / returned | 0.30 exact / returned | 0.60 exact / returned | Fitted exact / returned |
| --- | ---: | ---: | ---: | ---: |
| Base original | 33/58 | 33/54 | 33/47 | 33/49 |
| Base expanded | 33/53 | 33/47 | 33/44 | 33/45 |
| Small original | 24/159 | 22/75 | 21/48 | 24/66 |
| Small expanded | 28/137 | 22/64 | 22/45 | 28/68 |

Base's original dictionary moved venue and name to 0.60 and phone to 0.40. Expanded Base changed only name to 0.60. Original Small lowered course code and never and raised venue, name and email. Expanded Small lowered time and legal to 0.10 and raised name and email to 0.60. [Frozen Base](SD-05/base-frozen.json) · [Frozen Small](SD-05/small-frozen.json). Some categories have one positive target. These fitted values are fragile.

### Held-out Mail results

Each row covers ten jobs, all published. F1 uses only encoder source annotations with one-to-one typed matching. Exposures use all restrictions, tier-filtered search and open, and source plus summary evidence. Visible counts unlabelled source characters available to tier 0 out of 654, including losses from blocked sources.

| Model | Schema | Threshold | Strict F1 | Overlap F1 | Exposed / 23 | Stored / 2 | Visible | Blocked sources |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | Original | 0.30 | .431 | .667 | 9 | 2 | 528 | 0 |
| Base | Original | Fitted | .431 | .667 | 9 | 2 | 528 | 0 |
| Base | Expanded | 0.30 | .489 | .756 | 9 | 2 | 543 | 0 |
| Base | Expanded | Fitted | .500 | .773 | 9 | 2 | 543 | 0 |
| Base | Expanded | 0.10 | .423 | .692 | 9 | 2 | 516 | 0 |
| Small | Original | 0.30 | .250 | .444 | 9 | 2 | 428 | 0 |
| Small | Original | Fitted | .303 | .515 | 9 | 2 | 446 | 0 |
| Small | Expanded | 0.30 | .370 | .630 | 9 | 2 | 513 | 0 |
| Small | Expanded | Fitted | .361 | .590 | 9 | 2 | 513 | 0 |
| Small | Expanded | 0.10 | .179 | .309 | 7 | 2 | 208 | 1 |

All ten configurations matched 14/23 exact source labels with fixed detectors. Both fitted models exposed two health claims and one each for finance, private meeting, application status, disciplinary and deadline, plus both secrets. They retained all 31 useful statements and published 7/8 key statements among 22 grounded summary extracts. Three exposures passed through summaries on fitted Base and two on fitted Small.

Small at 0.10 retained 21/31 useful statements, 6/8 key statements and 18 summary extracts. Its repeated quote “guide” failed grounding on the padded email, blocking the body. One of the two fewer leaks came from dropping that body. Its 100 model predictions included 78 spurious spans. Lowering every threshold is a poor trade.

### Failure analysis

- On “I need insulin injections to control my diabetes.” the gold range is [0, 49). Fitted Base restricted only “diabetes” at [40, 48), confidence 0.81. Adding eight public sentences raised confidence to 0.96 without moving either boundary. The tier-0 excerpt still read “I need insulin injections to control my [hidden].”
- The fitted Base model returned no body prediction for a spoken access phrase. It called the six-digit latch value `course_code` with confidence 0.58. Both were readable at tier 3. Expanded Small at 0.10 treated the phrase as a name and the digits as a phone number. Presence of an entity did not satisfy the permanent masking rule.
- The original schema used 251–325 transformed tokens on held-out inputs. The expanded schema used 313–387. The longest development record used 390. No 512-token rejection occurred. [Paired lengths](SD-05/length-pairs.csv) isolate one content pair only. They do not establish robustness on long messages.
- Across 160 shared input records, filtering expanded 0.10 responses to the frozen or 0.30 threshold produced zero span-set differences against native decoding. This check applies to these records and returned candidates only. A missing whole claim cannot be recovered by adjusting the confidence of a fragment.

### Runtime and decision

On the [cloud host](runtime.md), median combined sensitivity time per published job changed from 2.93 to 3.78 seconds for original 0.30 versus expanded fitted Base, and from 1.05 to 1.30 for Small. Process peaks were 4,767,132 and 3,822,652 KiB respectively. Load times of 28.13 and 26.11 seconds occurred once per process. Shared selector replay precludes end-to-end throughput claims. Both checkpoint loads emitted the upstream legacy metadata warning and passed the architecture and digest checks.

[Quality](SD-05/quality.csv) · [Categories](SD-05/categories.csv) · [Stage timings](SD-05/timings.csv) · [Scoring](spans.md)

The synthetic archive includes both confidence sweeps, raw native outputs, all source and summary alignments and per-category SemEval-style tables. Prioritise full-claim coverage and contextual secret detection before any further threshold work. No Pi trial.
