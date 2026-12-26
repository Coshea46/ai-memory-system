# SD-11 · Does better detection survive publication?

26 December 2026 · [Design](SD-08-design.md) · [Frozen choices](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/PLAN.md) · [Runner](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/README.md)

**Decision.** No promotion. Combining two classifiers prevented six additional label exposures compared with MiniLM plus the access rule. It cost 20 complete public statements and removed both benign bodies from one family. Both approaches stored and exposed the same access secret in two presentations.

## Protocol

Run the actual Mail worker on a temporary account and SQLite database per message. Reuse a digest-checked SD-02 Qwen ranking per input so selection is paired. All arms retain deterministic rules, Presidio, grounding, alias propagation, permanent masking, summary rechecking, embeddings and all four search/open tiers. Compare every stored view against Mail rendering and the opened response. This isolates sensitivity from selector variation. The fixed-only row is an ablation. SD-01 used separate Qwen selection and summary on different cases.

## Paired results

Every row uses the same 96 emails, 48 families, 145 labels, 68 contextual claims and 16 never values. Access is the contextual value rule. Both combines MiniLM and GLiNER Base classifications by union. Entities adds the 13 remaining categories from the same GLiNER checkpoint's span head, filtering out its claim labels. Count leaked labels once if any alphanumeric position is visible at any prohibited tier. Summary leaks are a subset here. The number of stored never labels equalled the number exposed.

| Sensitivity addition | Emails leaking | Labels leaking | Context | Never | Via summary | Tier 0 / 1 / 2 / 3 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Fixed only | 78 | 91 | 66 | 16 | 68 | 83 / 87 / 65 / 16 |
| Access | 65 | 77 | 66 | 2 | 57 | 75 / 73 / 51 / 2 |
| MiniLM | 28 | 31 | 10 | 16 | 26 | 21 / 29 / 27 / 16 |
| MiniLM + access | 15 | 17 | 10 | 2 | 15 | 15 / 17 / 15 / 2 |
| GLiClass Base + access | 21 | 25 | 18 | 2 | 22 | 19 / 21 / 23 / 2 |
| GLiNER Base + access | 22 | 23 | 12 | 2 | 15 | 21 / 19 / 13 / 2 |
| NLI xsmall + access | 20 | 23 | 12 | 2 | 17 | 21 / 19 / 15 / 2 |
| Both + access | 11 | 11 | 4 | 2 | 9 | 9 / 11 / 9 / 2 |
| Both + entities + access | 6 | 6 | 4 | 2 | 4 | 4 / 5 / 4 / 2 |

All 864 jobs completed. No blocked sources. Fixed source annotations matched exactly across these nine configurations, including the GLiClass dependency overlay. Every job rechecked its summary. Recheck did not catch repeated mistakes shared by both scans.

## What the user can read

7,678 public body and attachment characters include 1,889 omitted by selection in each arm. Count unique Unicode alphanumeric positions outside authored ranges. A useful statement must be visible in full at its permitted tier. Of 230 authored statements, 214 could be disclosed and 112 were public. Sixteen emails had no sensitive labels.

| Addition | Public characters visible / hidden | Public useful at 0 | Useful at own tier | Negative bodies unavailable | Public key summaries at 0 / 16 |
| --- | --- | ---: | ---: | ---: | ---: |
| Fixed only or access | 5,573 / 216 | 107 | 208 | 0 | 11 |
| MiniLM with or without access | 4,981 / 808 | 103 | 198 | 0 | 8 |
| GLiClass Base + access | 4,654 / 1,135 | 85 | 178 | 0 | 3 |
| GLiNER Base + access | 4,698 / 1,091 | 83 | 178 | 1 | 1 |
| NLI xsmall + access | 4,956 / 833 | 99 | 191 | 0 | 4 |
| Both + access | 4,306 / 1,483 | 83 | 172 | 2 | 1 |
| Both + entities + access | 4,098 / 1,691 | 61 | 150 | 3 | 0 |

Selection credited 222/230 useful statements. All arms recovered 50/80 eligible key sentences. The access rule reduced published summary statements from 234 to 223. All published summaries matched their evidence. Those measures alone would obscure substantial loss of public information.

**Entity ablation.** Adding span extraction protected five address labels, all repetitions of one detail. It cost another 22 complete public statements and eliminated the last visible public key summary. The full union had 133 exact matches but 268 additional annotations. MiniLM with access had 107 exact and 91 additional. Exact-first F1 was .487 versus .624. The separate native scorer can match an overlapping prediction first. For MiniLM with access its strict count was 86 rather than 107. Use the publication results to decide safety.

**Earlier 38 messages.** Fixed exposed 39/134 labels. MiniLM with access exposed 14. Adding GLiNER Base classification gave 13. Both additions still exposed four of seven never values. Public useful statements fell from 29/37 to 23 and 19. The public rehearsal sentence occurs twice in test-16-6. Count one useful fact if any full occurrence survives. Requiring one unique occurrence had stopped the first audit. Sensitive gold remains uniquely grounded.

## Inspect the failures

- **fresh-30-0.** “Punch in [masked] to lift the barrier.” The secret at [9,15) had meeting_time and an overlapping course_code, both tier 1. No never annotation. The value survived storage and appeared from tier 1 in source and summary.
- **fresh-15-0.** “My badge was revoked after I copied the answer sheet.” Neither classifier marked the disciplinary claim [0,53), tier 3. It appeared in both paths. The tier 2 permit refusal in fresh-23-0 failed similarly.
- **fresh-17-0.** “They docked my pay for repeatedly arriving late.” MiniLM missed both labels. The union recovered finance and disciplinary on the same [0,48) range. That is one sentence and two recovered labels.
- **fresh-44-0.** The union marked “The workshop covers savings and interest rates.” as finance and “Move the chairs inside.” as private_meeting. The whole body disappeared from tier 0. This accounts for one of the two unavailable negatives.

## Negative controls

Four injected source failures, over-budget input, nonfinite scores, missing category and missing unit, produced four failed jobs and zero views. A summary-only missing unit completed with summary_partial, zero summary text and nine checked source views across tiers. The first harness assertion incorrectly expected the entire job to fail on a summary error. Inspection confirmed the component-specific contract in Processor.ingest. The corrected test checks both summary suppression and source protection. Structural failure handling cannot detect a plausible but wrong empty answer.
