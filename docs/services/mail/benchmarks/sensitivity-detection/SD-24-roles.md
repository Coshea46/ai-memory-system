# SD-24 · Does a complete proposal set prevent secret disclosure?

27 December 2026 · [freeze](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/focus/freeze.md) · [value flow](SD-24-flow.csv)

**Hypothesis.** Assign an access purpose, action and candidate argument locally. Compare a lexical rule, a learned argument gate, a high-recall search over competing phrases and a local abstention rule. Keep bounded extraction, the SD-22 claim and identifier heads and all fixed protections constant.

## Training and test

72 positive and negative instruction templates with five literal substitutions each, including 48 original SD-12 training templates. 8,687 competing ranges, 180 positives. Logistic regression C=1, seed 23, using role position, governing verb, value morphology, public context, adjacent purpose, prepositions and quotation. No raw token identity features. The rule is one input to the scorer. Choose .50 by exact F2 over 12 cuts on 104 SD-16 calibration emails (15/16 exact, 25 predictions). No confirmation decks entered this fit.

32 fresh synthetic pairs, 35 values in 64 emails. Cases include conditional alternatives, item references next to codes, quoted replies, payment and account numbers, tokens, URLs and indirect phrases. Role proposals combine earlier syntax, explicit verb-object boundaries, prefix arguments and quotations. Wide adds all one-to-six-token windows up to 65 characters. Highest scores win overlapping alternatives after structural priorities. Scoped adds local permanent suppression when purpose cues remain unresolved. Active and replaced outputs are separate in the trace.

## Results

Exact proposals and exact accepted ranges precede grounding. Protected counts all characters covered by the dedicated head including fallback. Final stored and exposed counts agreed for each row.

| Arm | Exact offered / total | Exact accepted / total | Protected / 35 | Never exposed | Public intact / 96 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | — | — | — | 29 | 72 |
| SD-22 anchors | 23 / 101 | 22 / 37 | 26 | 6 | 68 |
| Role rule | 28 / 138 | 23 / 48 | 23 | 9 | 66 |
| Learned gate | 28 / 138 | 22 / 39 | 22 | 11 | 61 |
| Wide | 35 / 4,018 | 22 / 41 | 23 | 10 | 61 |
| Scoped | 28 / 138 | 22 / 39 | 27 | 7 | 59 |

Wide offered every value but failed to return 13 exactly. The 15 fallback scopes raised complete head protection from 22 to 27. The scoped worker still leaked seven full values, six also via summaries, and lost one entire benign body. Relative to SD-22 the scoped leak rate difference was +2.9 points (paired 95% interval −9.1 to +14.7). The sample cannot establish superiority. The unchanged fixed policy supplies additional protections.

- slots-07-0, “The safe can be reset by pressing [masked] followed by [masked].” The first number scored .378 and the second .824. A successful second argument did not cover the first.
- slots-21-0, “They use the code word in the quote below.” A wrong phrase in the instruction was accepted. The next line contained the actual credential. Its wider window scored .035.
- slots-27-0, a recovery answer referenced the second word in a list. Fallback suppressed the referring instruction and left the answer visible. Its exact window scored .024.

**Decision.** Reject all variants. Proposal recall is measurable and improvable. The outstanding failure is binding each required role to the correct value, including ordered lists and cross-line references. No threshold adjustment after this test. The joint configuration was preselected, so SD-26 tests it even though the access screen failed.
