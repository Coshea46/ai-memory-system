# SD-22 · Can secondary labels and local anchors close the remaining gaps?

27 December 2026 · [protocol](SD-16-protocol.md) · [run matrix](SD-22-results.csv) · [native metrics](SD-22-native.csv) · [value flow](SD-22-flow.csv)

**Decision. Keep the Pi gate closed.** Exact employee, student and home anchors helped on the designed cases. Two partially disclosed claims remained. Utility failed on every test configuration. The secret head used here exposed eight values in SD-21.

## Protocol

32 additional pairs, 64 messages with individually authored public carriers and subjects. Six presentation formats. 27 contextual labels including overlaps, nine exact entity values, three secrets, 32 benign controls and 96 public statements. Freeze before scoring. Keep SD-21 envelope and its secret logic fixed. For typed closure, bridge two positive clauses at the stronger restriction, permit additional personal labels above .35 and use .25 for uncategorised personal units. The latter maximised exact F2 over ten cutoffs on calibration (33/36 correct, 39 predictions). Keep previous abstentions. Add anchors for labelled staff and student numbers and residential constructions as a separate step.

## Matched publication

| Arm | Exact claims / 27 | Claim leaks | Entity leaks / 9 | Never stored and exposed / 3 | Any leak / 39 | Intact public / 96 | Body available / 3,930 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 0 | 27 | 9 | 3 | 39 | 75 | 3,280 |
| Earlier MiniLM + access | 7 | 5 | 6 | 2 | 13 | 65 | 2,794 |
| SD-19 conservative | 8 | 6 | 7 | 1 | 14 | 65 | 3,058 |
| SD-21 envelope | 8 | 6 | 7 | 0 | 13 | 64 | 2,986 |
| Typed closure | 15 | 2 | 7 | 0 | 9 | 64 | 2,983 |
| Closure + anchors | 15 | 2 | 0 | 0 | 2 | 64 | 2,983 |

Versus conservative, disclosure changed by −30.8 percentage points (95% paired family interval −48.6 to −16.3), public statement retention by −1.0 (−6.3 to +3.1). Closure removed three connector-only failures and one longer failure. Anchors removed all seven remaining entity leaks without losing another public statement here. These are targeted synthetic constructions with three examples per entity. The three access examples cannot show a reliable zero rate.

The final arm hid 636 unlabelled body alphanumerics and omitted 311. Five benign messages had a permanent mask. None lost its whole body. Nine jobs had scoped abstentions, 15 had partial summaries. Both remaining labels were visible at tiers 0, 1 and 2, neither at tier 3. One also leaked via summary.

- transfer2-000-0 exposed “and I can't see clearly.” after a hidden migraine statement. Both clauses must pass for the bridge to fire.
- transfer2-013-0 exposed “The federation is looking into it.” after an accusation. The anaphoric continuation was outside the protected evidence.

## Source NER with overlapping gold

Native nervaluate 1.2.1 on 39 ranges. Counts are correct / incorrect / partial / missed / spurious.

| Component | Scheme | P | R | F1 | Counts |
| --- | --- | ---: | ---: | ---: | --- |
| Arm | Strict | .219 | .410 | .286 | 16 / 21 / 0 / 2 / 36 |
| Arm | Exact | .288 | .538 | .375 | 21 / 16 / 0 / 2 / 36 |
| Arm | Partial | .397 | .744 | .518 | 21 / 0 / 16 / 2 / 36 |
| Arm | Type | .479 | .897 | .625 | 35 / 2 / 0 / 2 / 36 |
| Union | Strict | .112 | .359 | .171 | 14 / 23 / 0 / 2 / 88 |
| Union | Exact | .152 | .487 | .232 | 19 / 18 / 0 / 2 / 88 |
| Union | Partial | .224 | .718 | .341 | 19 / 0 / 18 / 2 / 88 |
| Union | Type | .264 | .846 | .402 | 33 / 4 / 0 / 2 / 88 |

The one-to-one exact-first matcher found 27 exact, ten partial, zero wrong-type and two missing in both components, with 36 versus 88 spurious. Overlap F1 .661 versus .451. Native assignment is order-sensitive on nested ranges. Retain both. Neither score authorises disclosure.

## Reproducibility

55 configurations and split combinations, 6,338 successful worker jobs across 572 unique emails. Subsets overlap full replays. No source block, two summary blocks in live main. All fixed source spans matched control. No leak appeared exclusively via summary. No implication that summary rechecking can be removed. All 68 live candidate calls reproduced the same scans, trace, revision, search views and opened content. The separate checked-in Qwen main control ran live on 14. Refit outputs were byte-identical. Three additional source fault injections (missing, duplicate, non-finite candidate scores) failed without publishing. A summary fault kept checked excerpts and withheld every summary. These four expected fault cases are separate from the quality runs.

| Live subset | Labels | Main leaks | Fixed leaks¹ | Earlier MiniLM leaks¹ | Candidate leaks | Intact public |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SD-19, 14 | 11 | 10 | 11 | 5 | 0 | 14 / 18 |
| SD-20, 18 | 12 | — | 12 | 7 | 0 | 9 / 24 |
| SD-21, 18 | 12 | — | 9 | 6 | 3 | 17 / 24 |
| SD-22, 18 | 18 | — | 18 | 5 | 1 | 13 / 22 |

¹ Matched subset of full replay jobs. No extrapolation to Pi throughput. Candidate names are conservative, integrated-safe, envelope and anchors respectively.

## Ranked research priorities

1. Keep joined target classification as the contextual baseline. Test selective qualification linking on a fresh set with ordinary adjacent sentences and explicitly separate qualification spans. The closure rule still requires both sides to score positively.
2. Retain the anchored entity controls in research. Test different languages, formats, false anchors and public addresses before drawing any conclusion about coverage.
3. Treat secret resolution as the blocker. No detector dominated on repeat and probe. A detected phrase cannot certify that all required arguments are protected. Test explicit action–argument links and unresolved-role abstention with a separate fresh challenge.
4. Measure selection independently after locking detection. The primary omitted 1,478 of 8,882 public positions even for fixed-only. The current selection ceiling alone prevents the 90% body gate. Preserve fixed guards and summary checks. No deployment, merge or target-hardware trial.
