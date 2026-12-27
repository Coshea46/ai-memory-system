# SD-20 · Can the classifier recognise an ordinary command object?

27 December 2026 · [protocol](SD-16-protocol.md) · [candidate flow](SD-22-flow.csv)

**Question.** Masking the proposed phrase before encoding makes it harder to distinguish documents from passphrases. Does exposing the local object to the classifier reduce false permanent suppression?

## Protocol

Use 60 new paired families with a higher proportion of imperative public carriers, 120 emails, 24 contextual claims and 37 never values. Expand training equally for both variants with 48 action contrasts and additional older examples. Compare masked vectors with and without a 1.35-weighted intact target embedding. Keep the same proposals. Fit cutoffs only on SD-16 calibration. Compare the hybrids again with both thresholds held at .50. Treat these as local features only. No production logging.

## Worker results

Stored and exposed never counts agreed in every row. Value-only arms retain fixed guards and do not classify the 24 contextual claims.

| Arm | Never exposed / 37 | Public intact / 180 | Benign with permanent mask / 60 |
| --- | ---: | ---: | ---: |
| Fixed | 31 | 138 | 2 |
| Earlier MiniLM + access | 24 | 103 | 11 |
| SD-19 conservative | 4 | 76 | 41 |
| Masked learned .15 | 8 | 95 | 31 |
| With object learned .10 | 8 | 106 | 24 |
| Masked hybrid .50 | 10 | 109 | 16 |
| With object hybrid .50 | 9 | 109 | 16 |
| Masked hybrid fitted .15 | 7 | 95 | 30 |
| With object hybrid .50 + claims | 9 | 107 | 16 |
| Same with fallback | 6 | 106 | 16 |

**Interpretation.** The matched .50 comparison recovered one more secret with identical public statement counts. The larger utility change versus SD-19 mixes training, cue logic and threshold changes. It cannot be attributed to keeping the object visible alone. In the full system fallback reduced nine leaks to six at the cost of one intact public statement. Compared with conservative, this retained 30 more public statements but exposed two more secrets. Both leaked two contextual claims.

## Failure path

Only 30/37 exact proposals existed. Both .50 variants accepted 25 exact matches. With the object visible, 28 values were fully covered before abstention, 31 after six source abstentions. The combined worker disclosed 8/61 labels, seven in full, seven via summaries and none via summary alone. Of 6,690 public body characters, 4,528 were available, 1,094 hidden, 1,068 omitted. The 18 live jobs reproduced replay but missed every leak.

- repeat-034-0, “That phone is protected. Draw [masked] to unlock it.” The action did not propose the credential.
- repeat-031-0, “The panel is expecting six digits. [masked] will do.” The number was present but not accepted.

**Decision.** Reject. Keep the controlled object ablation as evidence against attributing the improvement to one prompt or feature. Test missing constructions and the fallback trigger separately.
