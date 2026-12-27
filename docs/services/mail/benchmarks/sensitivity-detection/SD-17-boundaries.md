# SD-17 · What should the classifier see and protect?

27 December 2026 · [protocol](SD-16-protocol.md) · [full matrix](SD-17.csv)

**Hypothesis.** A short target plus explicit discourse cues can preserve both sides of a qualification without labelling the public instruction next to it.

## Method

Keep the Mail MiniLM encoder frozen. Train six class-balanced logistic heads, C=18, seed 17. Base uses 96 authored examples with four presentations each. Rich adds deduplicated labelled units from older decks. A training unit gets every claim category it intersects. Candidate boundaries therefore change the training rows. These are representation comparisons. They cannot isolate inference segmentation alone.

Fit global and per-label cutoffs by exact typed F2 over 20 thresholds on the 104 calibration emails. Ties prefer less collateral then proximity to .50. Include .35 as a common control. Compare target-only, concatenated neighbours, target markers, separate 0.35-weighted neighbour vectors and lexical cues. Clause proposals split punctuation and selected conjunctions and remove list markers. Join combines neighbouring statements with discourse or reversal cues unless the second looks routine. Propagation instead adds a spanning hit after individual classification. Within-source context only.

## 176 held-out emails · 62 claims

Global fitted cut, local decisions. Under counts claims missing even one adequately restricted alphanumeric. Outside counts masked positions outside **claim** gold, including other sensitive categories.

| Input | Train units | Exact / emitted | Under | Outside | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sentence, base | 384 | 19 / 83 | 24 | 1,037 | .262 |
| SD-14 regroup, base | 384 | 29 / 84 | 19 | 954 | .397 |
| Sentence, rich | 768 | 21 / 60 | 20 | 423 | .344 |
| Clause, target only | 769 | 38 / 78 | 15 | 307 | .543 |
| Clause, concatenated | 769 | 29 / 178 | 19 | 1,489 | .242 |
| Clause, marked | 769 | 36 / 332 | 5 | 3,478 | .183 |
| Clause, separate | 769 | 39 / 81 | 13 | 376 | .545 |
| Clause, cues | 769 | 37 / 69 | 16 | 161 | .565 |
| Join, target only | 744 | 52 / 66 | 9 | 269 | .813 |
| Join, cues | 744 | 53 / 58 | 9 | 110 | .883 |

The joined cue head at .60 gave the strongest exact F1 here. Per-label thresholds (.50, .55, .50, .60, .15, .50 in model order) changed that to 54/69, six under and 256 outside. With per-label clause cues, propagation improved 39/111 to 52/138, still eight under. A permanent uncertainty mask cut this to six but raised outside positions to 1,031. The marked context variant's high coverage came with hundreds of extra predictions. MiniLM has no supervised instruction-following objective for these delimiters.

**Decision.** Carry forward joined units with explicit cues for privacy testing. The primary worker was frozen from calibration, before reading these results. The head and segmentation remain coupled. Shared scaffolding and a handful of positives per category make cutoffs unstable.
