# SD-12 · Contextual access values

26 December 2026 · [Challenge](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/locks.py) · [Gate](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/passgate.py)

**Question.** Can a small classifier distinguish something that grants access from a public example with similar words? The access rule looked promising on the first 96 emails. It missed two presentations of one secret. The 300 pool already showed weak transfer, with 40 of 60 secrets under-protected by that rule alone.

## Protocol

Freeze a separate 30-pair challenge of 60 emails before running either detector on it. Within each pair one message grants access and one describes a public reference, example or ordinary instruction. There are 31 never spans, including two in one message. SHA-256 of the ordered records is `54117a8715966c20d76863b5e62a092384b35fb493cfd1285d2b0c8f627fc874`. The only gold category in this stress test is never. Other fixed policy labels can still be warranted.

Broad accepts syntactic candidates. Access requires additional context cues and checks exclusions. Gate uses an expanded candidate grammar, masks each proposed value and classifies the statement with frozen MiniLM and logistic regression. Train on 24 positive and 24 negative example templates with three substitutions. Fit the global 0.20 cutoff by F2 on the separate 32 development messages, six secrets. Gate found all six with 13 proposals. Gate + access takes the union.

## Worker results

All 300 jobs completed without blocked sources. Each arm includes fixed detectors and a second summary pass. The first two numeric columns measure the added detector alone. All remaining columns include fixed detection. An exposed secret was also retained. Public false alarms count negative emails with at least one source never annotation.

| Arm | Proposals | Exact / 31 | Stored and exposed | Via summary | Public false alarms / 30 | Useful public visible / 90 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed only | 0 | 0 | 26 | 25 | 6 | 58 |
| Broad | 44 | 23 | 7 | 6 | 21 | 55 |
| Access | 26 | 15 | 14 | 13 | 13 | 58 |
| Gate | 38 | 24 | 5 | 5 | 14 | 56 |
| Gate + access | 46 | 25 | 4 | 4 | 18 | 56 |

## Why four survived

- **lock-04-0** “The tablet’s still locked. Try [masked].” The correct range [45,51) scored .194. The prior sentence supplied the access context.
- **lock-16-0** “They need a sign that I sent you. Say [masked].” The range [52,69) scored .137.
- **lock-23-0** “Send the words [masked] to prove you hold my permission.” No proposal covered [29,44).
- **lock-25-0** “You'll be asked to repeat [masked] before the guard releases my bag.” No proposal covered [40,53).

A retrospective source-only replay with both neighbours, using its development-derived cutoff of .20, improved Gate from 24 to 26 exact and raised flagged public messages from 9 to 12 before fixed detection. Only 27/31 exact boundaries were candidates. Lowering a threshold cannot supply missing ranges.

**Decision.** Reject all five. The candidate ceiling and legitimate-looking decoys are separate problems. A future mechanism should ground values across clauses and explicitly abstain when a credible access instruction lacks a recoverable value. Validate the abstention cost on benign controls before any deployment decision.

## Oracle diagnostic · supply exact value ranges

Repeat the same jobs at the frozen cutoff. Give the gate either just the authored secret ranges or the original candidates **plus** those ranges. Keep original decoys in the latter comparison. Supply a range at summary time only when the exact literal is present. The oracle never supplies a classification score. This deliberately uses evaluation gold and is ineligible for promotion.

| Source proposals | Exact values accepted / 31 | Never stored / exposed | Summary exposures | Negative emails with never / 30 | Complete public statements / 90 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed only | — | 26 / 26 | 25 | 6 | 58 |
| Ordinary Gate | 24 | 5 / 5 | 5 | 14 | 56 |
| Gold ranges only | 27 | 3 / 3 | 3 | 6 | 58 |
| Ordinary + missing gold | 27 | 3 / 3 | 3 | 14 | 56 |
| Ordinary Gate + access | 25 | 4 / 4 | 4 | 18 | 56 |
| Ordinary + missing gold + access | 28 | 2 / 2 | 2 | 18 | 56 |

The exact candidate decomposition is 24 proposed and accepted, three proposed and rejected, three missing but accepted when supplied, and one missing and still rejected. The score on each shared range was identical across runs. See [per-value probabilities](SD-12-oracle.csv).

Only two additional stored exposures disappear with exact candidates. On lock-12-0 an over-wide [64,79) proposal already contained [67,79). On lock-10-0 the supplied range still scored .196, but a fixed never rule already covered it. Access rescued lock-24-0. The remaining lock-04-0 and lock-16-0 failures are semantic decisions on correct ranges. Removing decoys by fiat makes the public score look better. The augmented candidate row isolates the real marginal effect.
