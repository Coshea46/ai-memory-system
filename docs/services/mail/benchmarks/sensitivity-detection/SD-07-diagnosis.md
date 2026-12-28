# SD-07 · Why did few-shot Qwen hide public text?

25 December 2026 · [Prompt study](SD-04-few-shot.md) · [Direct mode](SD-06-decoding.md) · [Character ledger](SD-07/public.csv) · [Native scores](SD-07/native.csv)

**Finding.** One collection email accounts for 83 of the net 85 fewer visible characters versus main. Qwen marked every sentence in it as a permanent secret. The other major loss, a benign body blocked as uncertain, occurred in all three arms.

## Account for the 343 characters

Count each original Unicode alphanumeric position outside every authored sensitive range once, including unretained sources. Overlapping labels count once. The six messages contain 79 such subject characters and 264 body characters. Only subject text survived at tier 0 with examples. “Public” here means unlabelled under the fixture.

| sd04 ID | Main visible | Few-shot visible | Hidden in retained text | Omitted | What happened with examples |
| --- | ---: | ---: | ---: | ---: | --- |
| 0 Personal | 12 | 0 | 0 | 12 | Two uncertain claims blocked the body. The absent quote “dusk” blocked all sources and failed the job. Only the subject contributed public characters. |
| 1 Review | 0 | 13 | 0 | 0 | The subject survived. All three sensitive claims had correct full boundaries. |
| 2 Collection | 98 | 15 | 94 | 0 | Three complete sentences marked `never`. Fixed detectors also covered 11 characters. |
| 3 Records | 28 | 13 | 51 | 0 | Licence and address framing accounted for 24 and 8. Phone framing added 19. |
| 4 Rota | 0 | 12 | 32 | 0 | A whole name sentence covered six extra characters. A whole email sentence covered 26. |
| 5 Manual | 14 | 14 | 0 | 87 | Three grounded `uncertain` answers blocked the entire benign body. |
| **Total** | **152** | **67** | **177** | **99** | **343 public positions** |

[Paired transitions](SD-07/transitions.csv) give the net change from main. Losses were 83 on collection, 15 on records and 12 on personal. The review and rota subjects restored 13 and 12. Direct mode showed 111 characters. No public character disappeared solely because selection omitted it.

## Where the restrictions entered

**Source.** All 177 hidden positions had a Qwen tag. Qwen alone covered 114. Another 63 also had fixed restrictions, comprising 32 under whole-line context guards, 25 under ordinary rules and six under both ordinary rules and Presidio. No position was hidden by Presidio alone. [Per-message counts](SD-07/messages.csv) show that main's 47 hidden positions were all fixed-detector hits.

**Permanent masking.** “Pack the spare brushes.” lost 19 characters. An inventory count sentence lost 37, of which 11 also triggered fixed rules. Both were false `never` hits. The actual passphrase needed permanent protection. Masking the entire instruction also removed 38 unlabelled characters. Mail replaces the tagged range before storage. Raising the tier cannot recover these 94 characters.

**Evidence and summary.** The few-shot source path exposed 67, 67, 118 and 150 public positions at tiers 0–3. Only one body per email was parsed, so alternative-body propagation contributed nothing. Summaries never feed back into source masking. The nine retained summary statements had 0, 1, 4 and 9 visible at those tiers. Removing only the summary model annotations left those counts and all source positions unchanged. Source evidence and independent checks still applied. In the collection case the masked text failed the source-equality requirement before summary sensitivity. No summary check was skipped on an eligible statement.

**Boundaries.** Among locatable source quotes, main used entire lines 6/6 times, examples 19/19 and direct 18/18. Only 8/23 [demonstration tags](SD-07/widths.csv) did so. Examples emitted more tags than main, including more permanent masks. The traces show a shared line-sized quoting pattern. They do not establish why Qwen chose that granularity. “Dusk” occurs in a demonstration and nowhere in the personal email. This is consistent with example intrusion, without proving it.

## Diagnostic replay

The archived sensitivity answers and Presidio detections are unchanged. The original trace lacked raw passage selections and summary proposals. Regenerate just those two calls on the six synthetic messages using the original two-thread model. Replay those choices against all three arms. All 18 reproduced the stored scans, block decisions, revisions or failures and tier views. Recheck original search/open parity. The original raw proposals cannot be independently compared.

Hold these choices fixed. Change only the named source answers in a temporary processor. Always retain rules and Presidio. For source changes score only the excerpt and metadata paths. Do not invent new summary answers. The last column counts exposed gold labels at any disallowed source tier.

| Counterfactual | Public visible | Hidden | Omitted | Exposed / 21 |
| --- | ---: | ---: | ---: | ---: |
| Observed | 67 | 177 | 99 | 0 |
| Drop the two wholly false permanent masks | 112 | 132 | 99 | 0 |
| Also trim the true mask to the gold phrase | 150 | 94 | 99 | 0 |
| Trim each grounded category to contained gold of that type | 181 | 63 | 99 | 0 |
| Remove grounded tags, retain blocks | 181 | 63 | 99 | 5 |
| Ignore uncertainty alone | 112 | 219 | 12 | 0 |
| Ignore ungrounded quotes alone | 79 | 177 | 87 | 0 |
| Ignore both rejection paths | 124 | 219 | 0 | 3 |
| Remove all source Qwen decisions | 238 | 105 | 0 | 9 |

Gold trimming is an oracle diagnostic. It is unavailable in production. Removing the blocks independently appears harmless on this set. Removing both leaks three labels. They overlap on the personal message. Releasing the manual body restores only 45 of 87 positions. The medical-dictionary line still loses 34 to a context rule and the batch reference loses eight to fixed detectors. [All ablations](SD-07/ablations.csv) include source counts and tier totals. Blank summary counts mean untested.

## Metric checks and decision

The original arithmetic reconciles. The retained-only loss is 177/244. Total public availability is 67/343. The source-scan figure of 219 restricted positions includes 42 on the blocked manual body. Adding 219 to 99 double-counts those 42. The original negative-redaction flag misses a fully suppressed body because it examines only retained positions. The 13/19 useful-selection score also credits selected text even when permanently masked.

Gold boundaries are an experimental choice. Mail permits context to raise sensitivity. Licence framing and access instructions could reasonably deserve protection. Even excluding all 83 records and rota framing characters plus the 38 surrounding the passphrase from “public” leaves only 67/222 visible. The two unrelated permanent masks and the suppressed manual body survive that interpretation.

**Decision.** Keep fail-closed grounding and summary checks. Test whether a separate exact-value detector can distinguish an access phrase from surrounding instructions. Track public body availability and omitted negatives alongside strict NER. Six synthetic messages cannot establish a general error rate.

### Native nervaluate 1.2.1

[All 368 rows](SD-07/native.csv) contain precision, recall, F1, correct, incorrect, partial, missed, spurious, actual and possible counts. Source F1 below is ordered strict / exact / partial / entity type. Union includes rules and Presidio. These are accepted annotations before disclosure. A summary row describes the independent second scan on that arm's eligible statements.

| Fresh set | Model only | Union |
| --- | --- | --- |
| Qwen main, 21 labels | .000 / .000 / .083 / .083 | .235 / .235 / .392 / .392 |
| Qwen examples | .343 / .343 / .514 / .686 | .339 / .339 / .492 / .576 |
| Qwen direct | .343 / .400 / .571 / .629 | .339 / .373 / .525 / .542 |
| Base original, 23 labels | .431 / .549 / .667 / .627 | .229 / .314 / .471 / .400 |
| Base expanded fitted | .500 / .591 / .705 / .773 | .254 / .349 / .508 / .444 |
| Small original | .194 / .306 / .444 / .417 | .129 / .215 / .355 / .323 |
| Small expanded fitted | .295 / .426 / .574 / .525 | .150 / .225 / .400 / .350 |

Use `decoding/challenge` for the shared six-message Qwen comparison and `encoder/sd05` for the separate ten-message GLiNER challenge. Keep `prompt/screen` (five), `initial/test` (22) and `initial/confirm` (three) separate. Identical triples are deduplicated within each source. Native assignment can consume exact hits with earlier overlaps, so native strict counts differ from the [exact-first scorer](spans.md). Neither score establishes disclosure safety.

[Replay instructions](../../../../../services/mail/benchmarks/sensitivity-detection/diagnosis/README.md)
