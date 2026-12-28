# SD-13 · Does a better combined score transfer?

26 December 2026 · [Cases](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/transfer.py) · [Selection record](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/PLAN.md)

**Hypothesis.** The five address exposures prevented by adding the entity head in SD-11 came from one recurring literal. Check six new addresses alongside the six claim categories, each with five new private examples. Pair each with a benign message on the same topic. Reuse the same rank digest across arms.

The 72 emails contain 36 positive labels and 108 public useful statements. Every private email has one labelled detail and an unrelated instruction. Each negative has two public statements. No secrets in this split. SHA-256 is `1a1da4b48a3babd5bf2e29def56128de838df748035c925617bd441f841972d0`. Freeze before transfer inference. Earlier failures motivated the new scenarios. The extra MiniLM .50 reference was chosen after the common-cutoff check on the earlier set.

## Results

All 360 jobs completed. Each leaked label appeared in the summary as well as the source. All model arms retain fixed protection and the access rule. Both combines MiniLM and GLiNER Base classification. Entities adds the 13 other categories from the GLiNER Base span head.

| Arm | Claims leaked / 30 | Addresses leaked / 6 | Public statements intact / 108 | Public body characters / 3,366 | Negatives fully unavailable / 36 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 27 | 3 | 96 | 2,475 | 1 |
| MiniLM .35 | 1 | 1 | 83 | 1,931 | 1 |
| MiniLM .50 | 2 | 2 | 86 | 2,087 | 1 |
| Both | 1 | 1 | 52 | 1,139 | 9 |
| Both + entities | 1 | 0 | 31 | 853 | 15 |

**transfer-21-0.** “The council approved my housing request.” Application status [4,44) requires tier 2. The largest combination labelled only “housing request” as public_venue at tier 1. It labelled the greeting and the unrelated instruction as private_meeting. An apparently sensitive classification elsewhere did nothing to protect the decision.

**transfer-30-0.** The exact address in “I live at 81 Dahlia Crescent.” survived the fixed and MiniLM scans. The entity combination protected it. Whole-claim classifications can incidentally protect an address without locating it correctly. Check the exact source CSV separately.

**Decision.** The higher MiniLM threshold recovered three extra public statements and leaked two more labels. Adding a second classifier at the original threshold recovered no additional protected labels in this split. Adding the entity head prevented one leak at the cost of another 21 public statements. Reject all five. The test still favours aligned claims and a single style of correspondence.
