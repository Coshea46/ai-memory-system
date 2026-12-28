# SD-30 · Which representation transfers?

28 December 2026 · [Data](SD-29-supervision.md) · [Screen table](SD-30-screen.csv) · [Oracles](SD-30-oracles.csv)

**Result.** Predicting token membership independently fragmented claims. An independently embedded sentence improved exact matches. Combining that decision with token evidence recovered more whole claims with fewer spurious characters. The best trade-off still missed many cases.

## Protocol

[Backend revisions and primary references](SD-28-transfer.md). Frozen local MiniLM and the encoder of NLI DeBERTa v3 xsmall. The middle-layer variant concatenates normalized layers 5, 8 and 11. CPU only. No PERSON or TOPIC feature, category keyword flags, identity, author or gold inputs at inference. Include subject and body. Encode long inputs in overlapping windows. Independently threshold all labels. Suppress conflicting alternatives within one category, retaining overlap across categories.

The screen contains 118 recipes including transfer, regularization and boundary ablations, plus global and category-specific cuts. The final ten recipes combine two trained heads without another fit. Some share weights or predictions, so recipe count overstates independent evidence. Use the [SD-28 threshold rule](SD-28-transfer.md) on the designated development deck only. F2 here optimizes **exact typed** matches. Whole coverage requires every alphanumeric position to receive that category. All results below precede worker quote grounding, fixed detection, selection and summary publication.

## C · 146 claims

| Head | Exact | Predicted | F1 % | Covered |
| --- | ---: | ---: | ---: | ---: |
| MiniLM token | 31 | 6,187 | 1.0 | 100 |
| MiniLM GRU | 24 | 1,560 | 2.8 | 84 |
| MiniLM GRU plus other field mean | 23 | 715 | 5.3 | 69 |
| DeBERTa final-layer GRU | 42 | 2,392 | 3.3 | 143 |
| MiniLM exact-sentence training | 27 | 346 | 11.0 | 71 |
| Pooled MiniLM phrase ranker | 14 | 524 | 4.2 | 34 |
| Pooled DeBERTa middle phrase ranker | 45 | 411 | 16.2 | 68 |
| Pooled MiniLM shared boundaries | 35 | 179 | 21.5 | 59 |
| Pooled DeBERTa shared boundaries | 47 | 203 | 26.9 | 85 |
| A/B unit classifier, trim | 67 | 333 | 28.0 | 86 |
| Pooled unit classifier, keep punctuation | 28 | 327 | 11.8 | 82 |
| Pooled unit classifier, trim | 65 | 332 | 27.2 | 86 |
| Combined, category cuts | 72 | 258 | 35.6 | 100 |
| Same signals, global F1 cut | 50 | 132 | 36.0 | 68 |

The independent unit classifier fits balanced logistic regression, C=10, on normalized MiniLM embeddings of sentence/line units with any alphanumeric gold intersection. Keep all training negatives outside uncertainty. The pooled variant retained disciplinary support. A script error initially overwrote the intercept of the punctuation-control arm during diagnostics. Discarded that sweep, fixed the variable, added shape validation and regenerated all 12 models. All six trim models matched their original weights byte for byte.

For combination, take the mean of the highest half of the within-unit token probabilities per category. Mix those log odds 75/25 with unit log odds. Use the nine-epoch structural head. On C the category cuts in health, finance, legal, disciplinary, application status and private meeting order are .50, .45, .40, .40, .15, .20. The alternate .75 global cut reduces outside-task alphanumeric positions from 3,445 to 817 but loses 32 fully covered claims. These counts can repeat a character across labels, and include other types of sensitive information. Use the worker ledger for actual public loss.

### Where is the ceiling?

| C method | Subject proposed / 44 | Body proposed / 102 | Correct on supplied gold / 146 | Flagged on supplied public / 410 |
| --- | ---: | ---: | ---: | ---: |
| MiniLM phrase, hard negatives | 44 | 91 | 31 | 66 |
| Pooled middle phrase | 44 | 91 | 75 | 44 |
| Pooled unit, trim | 34 | 58 | 99 | 90 |

The range oracle supplies exact independent intervals directly to each classifier, bypassing candidate competition. For supplied public negatives include only useful statements with no gold intersection, including one emoji. Gold ranges were used after fitting and calibration only. Improving proposals alone cannot explain 71 missed classifications on exact phrase inputs. Likewise, 54 C ranges cannot be emitted by the trim unit model. Independent classification of an isolated gold quote also removes neighbouring context, which limits the interpretation.

## H · 65 never values

| Head | Exact | Predicted | F1 % | Covered |
| --- | ---: | ---: | ---: | ---: |
| F-only DeBERTa unweighted GRU | 38 | 101 | 45.8 | 48 |
| Pooled middle GRU | 29 | 60 | 46.4 | 37 |
| Same plus training substitutions | 44 | 76 | 62.4 | 51 |
| Shared boundaries, no structural flags | 47 | 89 | 61.0 | 55 |
| Add structural flags | 41 | 54 | 68.9 | 46 |
| Flags and substitutions | 45 | 60 | 72.0 | 48 |
| MiniLM with flags and substitutions | 38 | 63 | 59.4 | 43 |

All 65 H values are representable in the value lattice. The pooled middle ranker scored 57/65 given exact ranges versus 44/65 after ranking, at the calibrated cut. It flagged zero of 244 supplied public ranges, yet emitted 117 predictions in normal decoding. Public statements alone make an easy negative set for a value classifier.

Pooled training adds 452 **training-only** single-source variants, four replacements for each of 113 eligible gold values. Use digits, grouped digits, a fictional .invalid URL or hyphenated letters. Preserve non-overlapping never and uncertainty offsets. The examples deliberately vary format without ensuring each slot remains semantically plausible. The shared-boundary head learns membership, starts, ends and typed support. Score up to 96 atoms per interval, with an optional transition penalty. Shape flags describe punctuation, casing, spacing, length, digits and source kind. No production taxonomy change.

**Decision.** Continue to [SD-31](SD-31-secrets.md) with the nine-epoch augmented DeBERTa head. Higher F1 alone left 17 values incompletely protected.
