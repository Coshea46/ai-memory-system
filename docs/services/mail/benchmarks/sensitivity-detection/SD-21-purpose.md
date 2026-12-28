# SD-21 · Does the purpose of a request justify a wider search?

27 December 2026 · [protocol](SD-16-protocol.md) · [candidate flow](SD-22-flow.csv)

**Hypothesis.** Identify a security purpose in the target or previous unit, expand the object grammar locally, and abstain when a security request lacks a value. Exclude routine-looking objects from the score-only phrase route. Keep the same SD-20 .50 object model and claim head. Compare with and without fallback on 54 additional pairs, 108 messages, 18 claims and 37 never ranges.

| Arm | Claims exposed | Never stored and exposed | Full label leaks | Public intact / 162 | Body available / 6,369 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 15 | 28 | 43 | 121 | 4,785 |
| Earlier MiniLM + access | 8 | 20 | 26 | 116 | 4,554 |
| SD-19 conservative | 4 | 10 | 12 | 108 | 4,440 |
| SD-20 integrated-safe | 4 | 6 | 8 | 115 | 4,414 |
| Purpose | 4 | 9 | 10 | 118 | 4,628 |
| Envelope with fallback | 4 | 8 | 9 | 117 | 4,504 |

The new search raised exact candidate coverage from 27 to 29. It accepted 24 exact, covered 25 completely and reached 26 with 21 source fallback masks. SD-20 covered 22 before and 27 after ten fallback masks. In the envelope worker, 1,059 public positions were omitted and 806 hidden. Tier 0/1/2/3 exposed 11/12/11/8 labels. Eight leaks appeared via both paths and four in excerpts only. The live 18 included one exposed secret and two claim leaks.

## Trace inspection

- probe-022-0, “Our doorman admits anyone saying [masked].” No proposal and the purpose condition failed.
- probe-029-0, “The guard checks for two words. Reply [masked].” The exact source-1 range [42,55) existed. Neither the threshold nor the context logic selected it.
- probe-049-0, “To unlock the tablet trace [masked].” A spurious [20,22) proposal was accepted in the same unit as the [47,58) secret. That disabled fallback. A hit in a clause is insufficient evidence that the security instruction has been resolved.

**Decision.** Reject. Fallback helps when no candidate exists but cannot certify completeness. The .50 hybrid from SD-20 gave the lowest secret exposure here. Its six failures exclude promotion. Test role-specific extraction with purpose, action and argument jointly constrained before extending triggers again.
