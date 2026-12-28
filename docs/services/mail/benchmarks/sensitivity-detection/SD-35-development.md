# SD-35 · Can Mail express the proposition?

28 December 2026 · [Specification v1.0](SD-35-specification.md) · [Reference pilot](SD-36-protocol.md) · [Coverage](SD-35-coverage.csv) · [Native metrics](SD-35-native.csv) · [One-to-one metrics](SD-35-first.csv) · [Replay](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/propositions/README.md)

**Decision. Test annotation agreement before training another detector.** The largest targeted exact-boundary gain came from allowing terminal punctuation. It did not change protection. Adding adjacent and clause ranges made most remaining boundaries available, at about six times the original candidate count. A selector still needs to recognise the right event, party, value and qualifiers without suppressing unrelated content.

## Protocol

Development only. Natural C (200) and targeted H (120) from the [SD-32 archive](SD-32-development.md), original annotations and thresholds unchanged. No other cohort contributed examples or scores. Use the archived Blend control, without a new fit. No new model comparison, independent confirmation or speed claim.

Generate proposals on original parsed subjects and bodies before consulting labels. Compare exact Unicode bounds, unique grounding using Mail locate, and the cheapest unique containing interval by extra alphanumeric positions. Each count below is a separate per-label oracle. No semantic prediction, joint capacity guarantee or permission to publish follows from a matching interval. All exact hits in these decks were unique.

| Inclusive candidate sets | C proposals | C exact /146 | H proposals | H exact /58 |
| --- | ---: | ---: | ---: | ---: |
| SD-32 trimmed units | 871 | 92 | 482 | 11 |
| Also original unit endings | 1,446 | 94 | 826 | 50 |
| Also windows of up to four units | 3,151 | 126 | 1,557 | 51 |
| Also windows of up to six clause pieces | 5,600 | 143 | 2,662 | 53 |

The last arm covers 44/44 C subject and 99/102 body ranges, 11/12 H subject and 42/46 body. Clause breaks use punctuation and coordinating or subordinating words. No pronoun, topic or category-dependent decisions. Adjacent windows can span unrelated speakers or public text. These are competing proposals for a later resolver, never automatic masks.

**Punctuation confound.** All 102 C body claims excluded final .?! marks. H included them in 41/46. The trimmed generator matched 0/46 H body claims, yet Blend already adequately protected 37. Allowing both endings matched 39/46 without changing a single disclosure. Do not compare raw exact F1 across authors as pure semantic performance.

Of 38 C contextual leaks, 24 lacked a trimmed exact candidate and one lacked a clause candidate. For H the counts were 10 and two of 12. A wider proposal space cannot be credited with preventing any of these leaks. For example, c-033 body [0,146) links a scare, a racing heart and “Same thing as last winter I think”. A joined range exists. Blend exposed 59 of 114 alphanumerics including through a summary. Its [148,194) appointment carried both health and private_meeting, each matched exactly.

## Where labels need a clearer contract

- c-041 [16,130) joins a placement offer to a timetable conflict. The independent status fact ends before “but”. Decide whether a follow-up can stand alone, whether it independently reveals the placement or whether it merely helps interpret the first fact.
- c-059 [345,384) “we still have your November declaration” was financial in context. Resolve the object from surrounding bursary evidence. A document reference alone does not imply finances.
- h-020 [0,76) describes attending a disciplinary hearing as a union representative. The nested private_meeting [19,75) omits the terminal stop. Both were adequately restricted without exact hits. Omitting the representative role could imply an unsupported allegation.
- c-014 [20,189) describes a family separation outside the six categories. Preserve uncertainty. Do not invent a medical or legal label. H has no new general-purpose category for such material either.

No retrospective relabelling. The new specification distinguishes parts requiring protection from semantic cores and evidence-only links. Historical labels lack those separate fields, so a semantic agreement score cannot be inferred from them.

## Values are a separate problem

On literal never ranges, single word or punctuation atoms matched 2/7 C and 22/65 H. Up to 16 consecutive atoms matched 7/7 and 65/65, at costs of 101,739 and 58,965 alternatives. A 96-atom budget added no observed hits. The audit counts these spans without running a classifier over them. Full proposal coverage does not tell a public reference from an access instruction or establish a safe length cap.

Blend union matched 5/7 C and 48/65 H never values exactly. It covered every value character, punctuation included, stored none and exposed none. H had 65 values in 52 messages, including multiple payment components and phrase-based access. Review and role logic had already been tuned against H. Permanent masking also removed 379 C and 601 H retained public body characters. No safety inference from those development zeros.

## Matched historical worker control

Replayed the recorded C/H Blend callback answers and Presidio spans on synthetic MIME with hard rules active through Worker.step and temporary SQLite. Two replays each reproduced scans and revisions for all 320 messages, 1,280 tier checks and 1,262 opened results. Eighteen checks had no open. Used a constant vector in single-record stores. This verifies processing, quote grounding, propagation, persistence and rendering with fixed responses. It does not revalidate model inference, prompt fit, embeddings or ranking. Disclosure and utility use the original worker ledgers. No isolated Presidio measurements.

| Blend union | C natural | H targeted |
| --- | ---: | ---: |
| Context native F1 strict / exact / partial / type, % | 25.6 / 33.0 / 42.3 / 42.3 | 6.5 / 9.8 / 28.3 / 32.6 |
| Context exact-first P / R / F1, % | 23.4 / 49.3 / 31.7 | 7.1 / 15.5 / 9.8 |
| Same-type overlap F1, % | 48.5 | 45.7 |
| Context adequately restricted | 108/146 | 46/58 |
| Context leaked / through summary | 38 / 20 | 12 / 8 |
| Typed leaks at T0 / T1 / T2 / T3 | 80 / 50 / 26 / 0 | 43 / 14 / 9 / 0 |
| Uncertain visible under permanent-hold proxy | 7/8 | 16/19 |
| Useful public statements intact | 284/409 | 181/244 |
| Benign body visible / hidden / omitted | 13,636 / 4,229 / 118 | 9,105 / 2,325 / 176 |
| Benign bodies entirely unavailable | 1/69 | 2/16 |
| Failed / partial revision / partial summary | 0 / 0 / 17 | 0 / 1 / 69 |

Exact-first assigns typed exact pairs before remaining same-type intersections. Native nervaluate 1.2.1 uses its own overlapping-label assignments. Evaluate the six contextual categories separately from never and retain both model-only and union counts. C has no disciplinary support. All-category leakage counts each protected range once per prohibited tier. Public utility counts intact alphanumerics outside annotated sensitive and uncertain ranges, keeping mixed statements separate. See [metric definitions](SD-34-diagnostics.md). Neither development deck satisfies the independent gate.

**Next test.** Issue the locked definition to separate readers and an independent reasoning predictor. Use evidence agreement and full literal protection alongside offsets. Keep the hard policy checks and the existing rejection decision.
