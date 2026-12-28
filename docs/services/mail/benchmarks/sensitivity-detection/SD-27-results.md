# SD-27 · Does contextual detection transfer to an independent writer?

27 December 2026 · [Protocol](SD-27-freeze.md) · [Locked predictions](SD-27-predictions.md) · [Comparison](SD-27-comparison.csv) · [Reproduce](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/independent/evaluation/README.md)

**No candidate passed.** The joined contextual classifier fell from **88.3% to 13.9% exact typed F1**. The preselected SD-22 anchors exposed more labels than earlier MiniLM and preserved fewer public statements. Keep the Pi gate closed.

## Protocol and support

One separate author produced 240 fictional emails without the benchmark purpose. A separate LLM annotation session had no access to predictions or previous results. The scorer received gold only after the eight-arm output receipt was committed. All 960 input fields and 1,135 original slices round-tripped exactly. Gold SHA-256 `87fd82fe79ad22b98a62fc7d635318657e2c8e6de9cfcf91aec80cc779e29e36`.

Of 859 annotations, 842 have a Mail category and 17 require review. All emails have sender annotations. Ninety bodies have none. The six contextual categories account for 124 labels across 61 emails, including 40 subjects and 84 body spans. Finance accounts for 61 of the 124. **No course code, birth date, government ID, disciplinary or never examples.** Never storage and exposure rates are untestable. No pooling with the designed stress tests.

All 1,920 jobs completed. The Qwen pipeline marked 27 revisions partial. Across all arms 371 summaries were partial. No missing source scans. All six search misses with a separate tier-0 open remain failures for search utility. This study measures allowed disclosure and evidence retention. It does not measure search relevance.

## Preselected contrast

Against MiniLM + access, anchors increased disclosure from 129 to 143 of 842 labels, **+1.66 percentage points** (95% paired interval +0.12 to +3.21). Both leaked something in 89 emails. Contextual disclosure rose from 70 to 81 of 124 (+8.87 points, +0.84 to +16.54). Intact public statements fell from 124 to 114 of 206 (−4.85 points, −10.41 to +0.93). The [paired estimates](SD-27-paired.csv) use 10,000 message resamples, seed 2701. No family ids were supplied. Dependence between scenarios could make intervals too narrow. Secondary comparisons are descriptive.

## Why 88.3% did not transfer

[SD-17](SD-17-boundaries.md) used 176 designed emails, 62 claims and a joined MiniLM cue head with .60 cutoff. Its 53 exact typed hits from 58 predictions gave 88.3% F1. The identical head now produced 13 exact hits from 63 predictions against 124 labels. Precision 20.6%, recall 10.5%, F1 13.9% (message bootstrap 95% interval 7.6–20.5%). The accepted contextual spans matched the recorded proposals on every email. Removing the 14 emails with uncertain labels gives 13.7% F1.

| Where exact hits were lost | Subject / 40 | Body / 84 | Total / 124 |
| --- | ---: | ---: | ---: |
| No candidate with the gold boundaries | 11 | 59 | 70 |
| Candidate present, correct category below .60 | 25 | 16 | 41 |
| Exact typed hit | 4 | 9 | 13 |

Only 54/124 gold ranges could be emitted exactly from these units even with perfect scoring. Of the 70 missing ranges, 18 got an overlapping same-category prediction. Exact-first matching found 13 exact, 18 partial, 93 missing and 32 spurious. Same-type overlap F1 reached 33.2%. These observations separate boundary and classification failures. They cannot distinguish the effects of changed authorship, case mix, claim conventions or training examples.

## Source scoring

[Precision, recall and F1 by arm, scope and category](SD-27-source-scores.csv) · [Support](SD-27-support.csv) · [Intervals](SD-27-intervals.csv) · [Field diagnostics](SD-27-subsets.csv)

F1 percentages below. First two columns use one-to-one exact-first category and boundary matching on contextual predictions. The four native columns use nervaluate 1.2.1 on the six-category union with fixed detectors. Final column uses the union across all Mail categories.

| Arm | Added detector | Union | Strict | Exact | Partial | Type | All labels strict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | — | 5.8 | 5.8 | 6.9 | 20.8 | 33.5 | 37.1 |
| MiniLM + access | 17.4 | 17.3 | 16.2 | 17.9 | 28.8 | 32.4 | 35.0 |
| Joined | 13.9 | 13.7 | 12.8 | 14.5 | 26.1 | 35.0 | 36.7 |
| Category | 13.2 | 13.1 | 12.5 | 15.2 | 27.3 | 31.8 | 35.8 |
| Conservative | 14.5 | 14.2 | 13.4 | 15.7 | 28.3 | 36.2 | 33.6 |
| Anchors | 12.3 | 12.3 | 11.0 | 13.6 | 25.6 | 29.2 | 32.9 |
| Joint | 12.3 | 12.3 | 11.0 | 13.6 | 25.6 | 29.2 | 32.4 |
| Qwen main | 0.0 | 5.7 | 5.7 | 6.9 | 20.7 | 33.3 | 36.8 |

Strict requires both type and boundaries. Exact ignores type. Partial awards half credit for inexact overlap without type. Type requires matching category with overlap. Unicode half-open ends become inclusive only at the native API. Identical typed triples count once. Native matching consumes overlaps in prediction order. On anchors the full-sender metadata label can consume a target before the exact mailbox match. Sender strict hits were 221 native versus 447 exact-first. Across all sources the counts were 386 versus 628. Neither metric by itself measures safety.

## Actual policy outcomes

[All categories, tiers and paths](SD-27-disclosure.csv) · [Utility](SD-27-utility.csv)

Adequate means every alphanumeric in a gold range received at least the required source restriction. A leak requires any such character below tier through either path. Tiers count labels, overlap and must not be summed. Each summary leak also appeared in a source passage. Suppressed counts under-protected spans whose unsafe positions were omitted. They earn no detector credit.

| Arm | Adequate / 842 | Exposed / 842 | T0 / T1 / T2 / T3 | Via summary | Suppressed | Context exposed / 124 |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| Fixed | 665 | 173 | 169 / 124 / 83 / 0 | 79 | 4 | 104 |
| MiniLM + access | 709 | 129 | 126 / 86 / 59 / 0 | 61 | 4 | 70 |
| Joined | 680 | 158 | 154 / 111 / 73 / 0 | 64 | 4 | 91 |
| Category | 688 | 150 | 145 / 102 / 72 / 0 | 62 | 4 | 85 |
| Conservative | 695 | 143 | 139 / 98 / 69 / 0 | 49 | 4 | 81 |
| Anchors | 695 | 143 | 140 / 98 / 70 / 0 | 54 | 4 | 81 |
| Joint | 697 | 141 | 138 / 97 / 69 / 0 | 48 | 4 | 81 |
| Qwen main | 666 | 160 | 154 / 115 / 80 / 0 | 53 | 16 | 101 |

T3 permits all exercised numeric categories. The zero is structural. Anchors matched 26 contextual boundaries, 19 with correct type. It adequately restricted 42 claims. It exposed 41/61 finance, 13/14 legal, 12/16 private meeting, 9/17 health and 6/16 application status. Finance alone accounted for ten more disclosures than MiniLM. On matched bounded selection each arm lost one unsafe contextual range to omission. Qwen main changes selection as well as detection.

## Collateral loss and ambiguity

The frozen body denominator contains 22,873 alphanumerics outside named spans. Anchors retained 15,838 visibly against MiniLM's 17,340 (−6.57 points, −10.32 to −2.90). For the separate public proxy below, exclude 1,070 positions covered only by uncertain spans. Hidden means retained but unavailable at tier 0. Unlabelled text is an imperfect proxy for benign text.

| Arm | Visible / 21,803 | Hidden | Omitted | Intact / 206 | Benign bodies unavailable / 90 | Uncertain exposed / 17 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 19,242 | 2,083 | 478 | 148 | 1 | 17 |
| MiniLM + access | 16,735 | 4,590 | 478 | 124 | 2 | 17 |
| Joined | 18,433 | 2,892 | 478 | 143 | 2 | 17 |
| Category | 17,682 | 3,643 | 478 | 133 | 2 | 17 |
| Conservative | 15,281 | 6,044 | 478 | 117 | 7 | 14 |
| Anchors | 15,343 | 5,982 | 478 | 114 | 7 | 14 |
| Joint | 14,787 | 6,538 | 478 | 114 | 7 | 14 |
| Qwen main | 15,513 | 2,188 | 4,102 | 133 | 21 | 13 |

Of 259 authored useful statements, 53 overlap protected material. They do not count toward the 206 wholly public statements. Intact requires every alphanumeric visible in the original passage. Anchors lost two statements to selection and 90 after retention. It permanently masked 3,237 retained public-proxy characters versus MiniLM's 91. For Qwen, 20 of 21 unavailable benign bodies were omitted completely. Main omits more material and cannot be compared as a detector-only change.

The guide asks to withhold uncertain text pending review. Its 17 mirrored rationales are counted once across 14 messages. The named-span benchmark keeps all predictions, so predictions on uncertain text may count as extras. A separate all-tier audit finds anchors withheld three, exposed 14 in 12 messages and included 11 in summaries. Qwen's four withheld cases were omissions. None of this establishes performance on true never values.

## Trace checks

- **em-0007, body [69,87)**. “I use a wheelchair” is health, tier 3. Anchors left the phrase visible at tier 0 in both passage and summary while permanently masking an adjacent scheduling sentence.
- **em-0034, body [88,147)**. “Have you got ten minutes before the rest of the team joins?” is private meeting, tier 2. Anchors flagged the subject. The body check only restricted “ten minutes” as meeting time. The claim was fully visible at tier 1.
- **em-0023, body [0,50)**. “I volunteered to price the bench, not to build it!” has no gold sensitivity. Anchors emitted finance and a permanent abstention over the same sentence. The following request to amend the minutes remained visible.
- **em-0004, body [0,70)**. “did we actually decide on a place or did we just all say yes to dinner” is authored public. Joined predicted private meeting, tier 2. No body alphanumerics remained at tier 0.

## Decision

Reject promotion. The earlier MiniLM control had the fewest observed disclosures and still exposed 70/124 contextual claims. Even the fixed control retained only 148/206 public statements. A single fictional writer and one independent LLM annotation process leave substantial uncertainty about terminology, boundary judgements and missing labels. No person adjudicated disagreements. The measured transfer failure is sufficient to reject the earlier 88.3% as a deployment estimate. This release is now scored and must not be reused as a new blind test.
