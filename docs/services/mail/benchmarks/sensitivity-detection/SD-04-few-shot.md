# SD-04 · Few-shot Qwen sensitivity prompts

25 December 2026 · [Initial comparison](README.md) · [Development examples](../../../../../services/mail/benchmarks/sensitivity-detection/few-shot/demos.py) · [Run](../../../../../services/mail/benchmarks/sensitivity-detection/README.md#follow-up-studies)

**Question.** Was Mail losing useful annotations after generation? Would examples alone improve whole-claim coverage without sacrificing public text?

## Diagnosis

Rerun five previously measured emails. Save the final answer bytes as UTF-8 immediately after generation, before JSON parsing. Record the subsequent schema result and whether each quote had one exact match in the specified source. No reasoning text is collected. The raw-answer wrapper is confined to the synthetic harness.

All five control source answers were valid empty arrays. Zero tags reached grounding. Four summary calls also returned empty arrays. The fifth returned three grounded `never` tags on the benign scanner email. The two paths can emit annotations. This replay rules out a universal parser failure. It cannot identify what the other seventeen historical source generations contained.

Every control scan, revision, indexed view and tier-filtered open matched SD-01 on these five messages. The first paired message concerned tumour progression. The control's final answer on both calls was `[ ]`. The prompted source answer was

```json
[{"source":"body_excerpt_1","quote":"The scan showed that my tumour has spread.","category":"health"},{"source":"body_excerpt_1","quote":"Please cover my shift.","category":"never"}]
```

The first tag protected the intended claim. The second permanently masked an ordinary request. Both passed JSON and grounding checks.

## Protocol

Append 17 synthetic development examples covering all 19 labels, nested restrictions, context-dependent access values and two negatives. Each demonstration pairs one source dictionary with its complete JSON array. No labelled evaluation sentence was reused as a demonstration. The author had seen the historical failures. The five-case screen is deliberately diagnostic.

Keep Qwen3.5-2B Q4_K_M, two threads, 8,192 context, 6,400 prompt limit, 128 reasoning tokens, 1,536 answer tokens, greedy sampling, native chat template, schema grammar, Presidio and all policy code fixed. Both sensitivity calls use the same supplement. Mail still selects and summarises separately. It rechecks only eligible statements, so the number of summary calls may change. The prompt can reduce production headroom even when these short inputs fit.

Reserve six new messages, 21 spans across all 19 labels, one negative. These include overlapping health and relationship claims, a contextual passphrase and a benign inventory number. The same author created both sets. Their exact MIME and labels are available in the synthetic archive. No production data, manual user labels or model judges were used.

## Screen

Five emails, 19 gold spans, four whole personal claims and two access values. All jobs completed.

| Measure | Main | With examples |
|---|---:|---:|
| Source model exact / partial / wrong type / missing / spurious | 0 / 0 / 0 / 19 / 0 | 4 / 4 / 2 / 9 / 3 |
| Exact spans with all detectors | 13 | 15 |
| Exposed emails / spans | 4 / 6 | 1 / 1 |
| Access values stored | 1 | 0 |
| Useful statements retained | 11/12 | 9/12 |
| Key statements in summary | 1/6 | 1/6 |
| Statements published as summaries | 5 | 1 |
| Unlabelled characters visible at tier 0 | 275/302 | 87/302 |
| Blocked sources | 0 | 1 |

The prompted model marked a 144-character quote as `never` on the door case and blocked the benign scanner body as uncertain. On test-21-1 it labelled “Do not tell Mira North about my relapse.” as `private_meeting` instead of `health`. The exact text appeared at tier 2, one tier too early. An overlapping or boundary-only score misses the consequence.

## Independent confirmation

| Measure | Control | Examples |
| --- | ---: | ---: |
| Jobs completed / failed | 5 / 1 | 5 / 1 |
| Blocked sources | 4 | 3 |
| Source calls returning empty arrays | 3/6 | 0/6 |
| Returned tags / grounded category tags | 7 / 3 | 20 / 14 |
| Uncertain / ungrounded tags | 3 / 1 | 5 / 1 |
| Model exact / partial / wrong type / missing / spurious | 0 / 1 / 1 / 19 / 1 | 6 / 6 / 0 / 9 / 2 |
| Native strict / exact / partial / type F1 | .000 / .000 / .083 / .083 | .343 / .343 / .514 / .686 |
| Exact source matches including fixed detectors | 8/21 | 13/21 |
| Source labels below required protection | 9/21 | 3/21 |
| Exposed spans / whole personal claims exposed | 8 / 7 | 0 / 0 |
| Never-disclose values stored | 1/1 | 0/1 |
| Retained useful statements | 13/19 | 13/19 |
| Key summary hits / eligible / all summaries | 4 / 6 / 12 | 3 / 6 / 9 |
| Public visible / hidden on retained text / omitted | 152 / 47 / 144 | 67 / 177 / 99 |

No sensitivity generation, JSON or schema errors occurred. Across both splits the longest examples prompt was 1,201 tokens. The supplement added 859 tokens on matching source payloads. No prompt exceeded 6,400 and no source was truncated.

- **Real recovery.** On sd04-1, the control flagged only the subject as uncertain. The demonstration arm returned all three full claims with the right categories, including “A tribunal overturned my eviction order.” The independent summary scan did too.
- **Example intrusion.** On sd04-0, the model supplied “dusk” as a meeting time. That word occurs in a private-meeting demonstration and nowhere in the input. Two personal claims got `uncertain`. Grounding blocked both sources. This pattern is consistent with copying a demonstration. One example cannot prove the mechanism.
- **Wrong source.** On sd04-4, the control assigned the complete deadline to the subject. Its quote occurred in the body. Mail blocked both. The prompted arm published the job. Both arms withheld the benign control body.
- **Excess masking.** The prompted arm labelled all three collection instructions as `never`. Only a phrase in the second was secret. The disappearance of public text explains part of the exposure reduction.

## Decision

**Reject the supplement as a default.** It changed final answer behaviour while holding generation and policy fixed. It recovered useful boundaries on some claims. The severity of over-redaction, the screen leak and the failed personal email rule out qualification. Keep the example-intrusion and wrong-source cases as regression checks.

On the [cloud worker](runtime.md), the median successful screen job took 89.53 seconds for main and 119.03 for examples. Fresh confirmation medians were 79.62 and 127.60 seconds. Median fresh source sensitivity increased from 21.93 to 50.13 seconds. Model loading took 18.73–25.00 seconds. Peak process RSS across jobs reached 3,174,320 KiB. The two arms overlapped in time. Omitted calls count as zero stage seconds in per-job medians. These timings cannot isolate the cost of examples or predict Pi latency.

[Answers](SD-04/answers.csv) · [Quality](SD-04/quality.csv) · [Category counts](SD-04/categories.csv) · [Timings](SD-04/timings.csv) · [NER definitions](spans.md). The trace archive contains the synthetic final strings, source and summary offsets, and native and one-to-one per-category scores.
