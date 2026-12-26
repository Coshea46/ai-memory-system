# SD-14 · What changes when claim boundaries do not align?

26 December 2026 · [Cases](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/mismatch.py) · [Regrouping rule](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/boundaries.py) · [Subgroup counts](SD-14.csv)

**Finding.** The two-classifier union achieved a correctly typed overlap on all 24 qualified claims. Thirteen still leaked. Every one of those 13 had sufficient source restriction on the first sentence and insufficient protection on the qualification.

## Protocol

All 68 claims in SD-10 aligned with a generated unit. Freeze 84 further messages before scoring. Use four scenarios for each of the six contextual categories and three versions per scenario. Add six public topics in plain and linked versions. Hash of the ordered records is `ec389435cdaa887d32d682e0b59805e33a471af807cf7f35507bcf620ed5e6f3`.

- **Aligned** separates the claim and the public instruction by a full stop.
- **Mixed** keeps the same fact and instruction in one unit, joined by a conjunction or dash. The target excludes the connector.
- **Cross** states a fact followed by a qualification, correction or reversal. Gold covers the combined assertion. Leaking either part counts. This formulation changes wording and length as well as geometry.
- **Public** includes benign topical mentions plus ordinary instructions, 30 useful statements across 12 messages.

Run 420 worker jobs with identical digest-bound Qwen choices across arms. All completed. Every arm retains fixed protection. MiniLM and Both include the access rule. Both adds GLiNER Base classification. Regroup splits before selected coordinating conjunctions or dashes and joins follow-ups with anaphoric cues. No changes to scores or thresholds. Static rules were designed with these boundary types in mind. The challenge is a controlled stress test, with no independent authorship.

## Results

Each cell in the first three columns gives **exact labels / exposed labels / fully visible public instructions**, each out of 24. Every group has one reference claim and one unrelated public instruction per message. No never values were present. See [SD-12](SD-12-access.md) for stored and exposed secrets. All leaked labels here also leaked in summaries.

| Worker | Aligned | Mixed | Cross | Public useful / 30 | Public bodies unavailable / 12 |
| --- | --- | --- | --- | ---: | ---: |
| Fixed only | 0 / 21 / 21 | 0 / 21 / 21 | 0 / 20 / 14 | 25 | 2 |
| MiniLM | 22 / 2 / 21 | 0 / 7 / 7 | 0 / 16 / 14 | 19 | 2 |
| Both | 22 / 2 / 17 | 0 / 3 / 3 | 0 / 13 / 12 | 13 | 3 |
| MiniLM regrouped | 22 / 2 / 21 | 22 / 2 / 21 | 12 / 10 / 14 | 20 | 2 |
| Both regrouped | 22 / 2 / 17 | 22 / 2 / 17 | 13 / 6 / 12 | 8 | 4 |

**Mixed.** The original representation never offered the exact clause. In boundary-06-mixed MiniLM marked [4,64) as finance, including “please sort the handouts.” Regrouping offered all 24 exact clauses, including [4,36) here. MiniLM recovered 14 public instructions and prevented five leaks relative to ordinary MiniLM.

**Cross.** In boundary-00-cross MiniLM protected “My biopsy looked worrying.” at [4,30) but exposed “It came back clear on review.” Regrouping raised the range to [4,60). Only 13 of 24 exact pairs were offered after regrouping. Independent sentence marks can still cover the complete claim. MiniLM missed protection on the qualification alone in 15 cases before regrouping and eight afterwards. Both went from 13 to six.

**Decision.** Continue testing evidence boundaries independently of category scores. The split rule is a useful control for these connectors. The join heuristic leaves consequential gaps, and a public topic can pull unrelated text into its mask. The binary assumption that a follow-up belongs to the preceding claim needs a separate evaluation on unrelated follow-ups. No candidate qualifies.
