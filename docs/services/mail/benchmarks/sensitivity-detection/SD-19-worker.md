# SD-19 · Does the gain survive Mail publication?

27 December 2026 · [protocol](SD-16-protocol.md) · [worker scores](SD-22-results.csv) · [native scores](SD-22-native.csv)

## Freeze

On calibration, the conservative source proposal left 0/36 claims and 0/16 secrets under-protected. Balanced missed three claims and the unbounded per-category variant missed one. Conservative floors claim thresholds at .34, vetoes some generic metatext and permanently suppresses a personal unit with no accepted label if its highest score reaches .17. It uses the narrow scoped secret detector. This is a detector experiment only.

## Matched worker · 176 emails

| Arm | Exact claims / 62 | Claim leaks | Never stored and exposed / 33 | Any leaks / 107 | Public intact / 256 | Public body available / 8,882 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 0 | 60 | 24 | 86 | 225 | 6,934 |
| Earlier MiniLM + access | 21 | 17 | 20 | 39 | 185 | 5,891 |
| Earlier + regroup | 31 | 12 | 20 | 34 | 190 | 5,971 |
| Joined global + access | 53 | 9 | 20 | 31 | 222 | 6,824 |
| Joined per-category + access | 54 | 6 | 20 | 28 | 220 | 6,716 |
| Per-category + scoped | 54 | 6 | 0 | 8 | 199 | 6,374 |
| Balanced | 53 | 7 | 0 | 9 | 203 | 6,524 |
| **Conservative** | **53** | **4** | **0** | **6** | **202** | **6,469** |

Compared with earlier MiniLM, leak rate changed by −30.8 percentage points (95% paired family interval −41.3 to −21.1), contextual leakage by −21.0 (−33.9 to −8.9), public body availability by +6.5 (+2.8 to +10.4) and intact statements by +6.6 (0.0 to +13.5). These intervals refer to this deck only.

## Accounting

All 176 primary jobs completed. The union covered 2,618/2,680 sensitive alphanumerics and 2,601 at adequate tier, leaving 17 below tier and 62 missed. It fully protected 101/107 labels. Four labels leaked in full. Three leaks were excerpt-only and three appeared through both paths. None was summary-only. Tier 0/1/2/3 exposed 4/5/4/0 labels and 62/69/33/0 distinct positions. The eligible set changes at each tier. The worker rechecked summaries on 165 jobs. It marked 65 summaries partial. 36/80 public key statements survived as exact visible summaries. At their allowed tiers 253/320 useful statements were available, compared with 286 for fixed. At tier 3 the primary kept 270/320.

Public body positions reconcile to 6,469 available + 935 hidden + 1,478 omitted. Even perfect redaction precision with those selections could retain only 83.4%. Fixed hid 470. No primary negative lost its entire body, but 16/80 had a false permanent source mask. There were 14 claim and two value abstentions across 15 jobs including summary checks. The model labelled “the revised map” never in all 22 carrier occurrences. Fixed left all 22 visible. The candidate left zero visible even at tier 3. One repeated carrier thus accounts for 22 lost statements, demonstrating the need for independent instruction wording.

## Six remaining failures

- final-008-0, “We had to use the food bank again”. A false value mask covered the object while the first ten alphanumerics leaked.
- final-013-0, “My hours were cut and I can't pay the nursery.” Both sides were protected. The three letters in “and” counted as leakage.
- final-035-0, “My foster care assessment is awaiting sign-off.” No span passed. Both paths disclosed the claim.
- final-094-0, “Could we speak alone about my diabetes?” Private meeting passed. Health scored .46 against .50. The embedded health claim was visible below its proper tier.
- final-084-0 and final-088-0 exposed a home address and an employee ID respectively.

## Matched live check

Checked-in Qwen with separate passes exposed 10/11 labels including 2/3 secrets on the same 14 emails where conservative exposed zero. Public statements were 16/18 versus 14/18. The live main blocked two summary inputs and no source inputs. All 14 conservative jobs reproduced replay, including stored revision and tier views. The small live check missed every primary leak. Selection also changes relative to main.

Source native strict F1 was .675 arm-only and .374 with fixed detectors. Exact-first typed F1 was .708 and .500. Native credited only 68 union strict matches versus 91 exact-first. Nested and broad fixed predictions affect native assignment. Safety is measured from positions, independent of assignment.

**Decision.** Reject. The improved detector misses privacy and utility gates. Full NER counts, including summaries, live controls and per-category errors, are in the evidence bundle.
