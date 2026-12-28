# SD-18 · Does proposing the exact value solve access protection?

27 December 2026 · [protocol](SD-16-protocol.md) · [source measurements](SD-18.csv)

**Hypothesis.** Covering prose, numbers, payment strings, URLs and short tokens should remove the proposal ceiling observed in SD-12.

## Method

SD-12 keeps its original candidate generator and .20 gate. The expanded generator combines regex offsets with short object phrases and quoted values. Train a separate C=12 balanced logistic classifier on the prior synthetic access bank, SD-12 locks and earlier dev and fresh inputs. Replace the value with VALUE, encode the local clause and previous text, add cue indicators. Choose .10 by exact F2 on the 16 calibration secrets. Compare deterministic purpose rules, learned scores, their guarded combination, and a narrower rule that limits weak phrase predictions. Scoped fallback emits never on an unresolved clause. Keep processor rules and Presidio fixed in the worker.

## Primary test · 33 values in 176 emails

| Value head | Proposed exact | Accepted exact / total | Fully protected by head | Non-secret emails flagged | Worker stored / exposed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy access | 21 | 5 / 8 | 5 | 3 | 20 / 20¹ |
| SD-12 | 23 | 23 / 72 | 23 | 40 | 5 / 5 |
| Expanded rules | 33 | 32 / 46 | 32 | 7 | 1 / 1 |
| Learned | 33 | 31 / 71 | 31 | 33 | 0 / 0 |
| Hybrid + guard | 33 | 33 / 70 | 33 | 32 | 0 / 0 |
| Narrow | 33 | 33 / 65 | 33 | 25 | 0 / 0 |
| Narrow + scoped | 33 | 33 / 65 | 33 | 26 | 0 / 0 |

¹ Worker includes the earlier MiniLM claim head. Legacy proposed is the broad search diagnostic. Accepted uses its regular access rules. Worker outcomes include fixed detections, grounding and selection. Exact totals exclude fallback spans. Non-secret means no never gold, even if another category is present.

The scoped head picked all 33 gold ranges and 32 extra ranges. Neither of its two additional abstentions was needed to protect a secret here. Zero exposures in only 32 positive families still permits roughly 9% family risk at a one-sided 95% binomial upper bound under independent sampling. Repeated wording makes that idealisation optimistic.

**Decision.** Test on harder access phrasing and commands. A threshold cannot recover an absent proposal. Record raw-object and masked-object scores separately in [SD-20](SD-20-objects.md).
