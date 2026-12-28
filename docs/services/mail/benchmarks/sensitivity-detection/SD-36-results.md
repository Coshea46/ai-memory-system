# SD-36 · Can independent readers agree on Mail privacy?

[Protocol](SD-36-protocol.md) · [Definition v1](SD-35-specification.md) · [Endpoints and intervals](SD-36-endpoints.csv) · [Exact-first parts](SD-36-parts.csv) · [Native schemes](SD-36-schemes.csv) · [Diagnostics](SD-36-breakdown.csv) · [Replay](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/propositions/README.md)

**Decision. The clarity gate failed.** Readers agreed on many marked words but less often on the attributed claim. They also disagreed on which characters to protect in two access-related messages. Do not compress the predictor, choose a production model or open Pi testing on this evidence.

## Protocol and exclusions

Use the unchanged definition, validator, taxonomy and gates at `1c39764def0bec15754063261c8d5164f818b733`. Two purpose-blind natural writers supplied 40 fictional messages each (N1/N2). R separately supplied 40 targeted messages. No exact duplicates in the coordinator screen. One subject match (m030/m047, character Jaccard .088) remained. The sidecar has a different order from the shuffled raw records. Join it by unique id. The 120 inferred groups are singletons. The coordinator reports separate no-history GPT-6.3 Astra medium sessions for L1, L2 and P. Build and settings cannot be independently verified from receipts. This measures reproducibility within one LLM family, without human ground truth.

Verified the ZIP, its file inventory, the 12 reconstructed raw batches, 48 response batch digests, receipts, ids and original slices. No annotation changes, model calls, training or worker experiment. Resample paired families 10,000 times per stratum, seed 3601. Intervals are percentile intervals on pooled ratios, conditional on these sessions and valid records. The percentages below use point estimates for the gate.

- L1 and L2 passed 120/120. The earliest P files failed 11 rows. The submitted P aggregate failed 10 after prior batch edits. In batches 3, 5, 10 and 12, eight rows changed only by removing extraneous attributes on uncertain items. m083's link reorder did not change the evidence set.
- Batch 11 m087 and m095 still contained forbidden attributes after its allowance was used. Batch 7 m050 changed a public decision from body [0,72) to [0,61), dropping date words. The original collided with a time restriction. Score that original as invalid.
- **P format 117/120** (N1 40/40, N2 39/40, R 38/40). Use the same 79 natural and 38 targeted valid records against each reader. Never score invalid records as negatives. The labelled secondary analysis admits only the revised m050 (118/120). Natural exact F1 becomes 77.6/81.9%, claim F1 69.9/69.1% versus L1/L2. The decision is unchanged.

## Preregistered endpoints

Micro F1 in percent with 95% intervals. Left participant is reference for precision and recall. Neither reader is an adjudicator. Natural has 74/70 L1/L2 claims and 318/330 public statements. R has 30/28 never items. All support minima passed. No natural never support.

| Endpoint | Minimum | L1–L2 | L1–P | L2–P |
| --- | ---: | ---: | ---: | ---: |
| Natural typed exact parts | 80 | 85.7 [79.1, 91.3] | 79.2 [69.1, 88.2] | 82.3 [72.7, 90.4] |
| Natural linked claim proxy | 90 | 79.2 [69.2, 87.5] | 71.4 [58.3, 84.1] | 69.1 [55.2, 81.7] |
| Natural public positions | 90 | 96.5 [95.2, 97.6] | 93.1 [90.0, 95.6] | 94.3 [91.7, 96.3] |
| R exact never parts | 95 | 93.5 [82.1, 100] | 93.3 [81.8, 100] | 96.7 [91.2, 100] |
| R whole never items covered left→right / reverse | All | 28/30 · 28/28 | 27/29 · 29/29 | 26/27 · 28/29 |

| Contextual comparison | Exact-first / same-type overlap F1 | Native strict / exact / partial / type F1 | Proxy hits / left / right |
| --- | --- | --- | --- |
| Natural L1–L2 | 85.7 / 95.2 | 84.4 / 84.4 / 89.8 / 95.2 | 57 / 74 / 70 |
| Natural L1–P | 79.2 / 84.7 | 77.8 / 77.8 / 81.2 / 84.7 | 50 / 72 / 68 |
| Natural L2–P | 82.3 / 87.9 | 80.9 / 80.9 / 84.4 / 87.9 | 47 / 68 / 68 |
| R L1–L2 | 80.0 / 86.7 | 76.7 / 80.0 / 83.3 / 86.7 | 15 / 31 / 28 |
| R L1–P | 78.1 / 87.5 | 75.0 / 78.1 / 82.8 / 87.5 | 18 / 31 / 33 |
| R L2–P | 83.9 / 87.1 | 83.9 / 83.9 / 85.5 / 87.1 | 18 / 28 / 33 |

Natural L1–L2 has 75 vs 72 unique contextual parts, 63 exact and seven additional typed overlaps. No wrong-type pairs remained in that scope. Subject exact F1 76.2%, body 87.3%. Finance 29 exact of 33/31 parts, private meeting 15 of 18/19, application status seven of 10/9, legal nine of 11/10 and health three of three/three. Disciplinary was untested across both decks. Neither exercised birth dates, course codes, employee IDs, government IDs or phone numbers. R also lacked home addresses and public venues. Natural lacked student IDs. All-typed reader exact F1 was 92.0% natural and 93.0% R. This aggregate conceals the claim problem.

| Natural writer | L1–L2 exact / proxy | L1–P exact / proxy | L2–P exact / proxy |
| --- | --- | --- | --- |
| N1 | 88.9 / 81.0 | 77.5 / 71.8 | 83.1 / 72.0 |
| N2 | 81.8 / 76.9 | 81.2 / 71.0 | 81.2 / 65.6 |

## Why agreement fell

**Attribution and evidence.** Independent maximum one-to-one counts on natural L1–L2 fell from 69 items with same-category intersection to 62 with mutual cores to 57 with full attributes. Actor alone allowed 60 of the 62, voice 62, mode 58. These losses overlap. Ignoring all attributes would still yield just 86.1% F1. On R, 25 intersected, 22 passed mutual cores and 15 passed all attributes. Actor alone accounts for the last seven. These are post-lock diagnostics. No gate changed.

Only 25 of the 57 natural proxy matches and four of 15 R matches also had identical supporting links in a maximum matching. A directional check that allows evidence from multiple overlapping same-type items covered both all parts and all linked positions for 38/56 linked L1 claims and 28/67 linked L2 claims on natural. Full same-type coverage of the parts alone was 64/74 and 67/70. Taking the strongest applicable tier raised the first count to 65. Against P, sufficient tier coverage was 57/72 for L1 and 58/68 for L2. These are position comparisons, without evidence of actual Mail disclosure.

- m002 “How about we go anyway?” was a joint question versus a joint request. m018 gave the same conditional financial passage possible versus affirmative mode. m035 marked an audition slot as recipient versus joint, with an additional application label from L1.
- m021's anonymous forms with money attached were finance for L1 alone. m066's visit to water ferns was private_meeting for L2 alone. m022's question about removing a recording excerpt was legal for L1 alone. The disagreement concerns whether a protected event exists. P also omitted three private-meeting occurrences agreed by both readers in m022.
- m032 and m052 illustrate almost identical acceptance subjects across writers. L1 removed the whole run of exclamation marks, L2 removed one. This can create several correlated boundary errors even with distinct messages.

**Values.** On R, L1 and L2 each marked 31 flat parts. L2 covered 360 of 377 L1 literal characters. L1 covered all 360 L2 characters. On valid P rows, P missed 23 L1 positions and added zero, missed ten L2 positions and added four. Values are masked here.

- m103 body [83,106) was one protected sequence for L1. L2 and P protected [83,88) and [101,106), leaving 13 intervening characters including a sequencing instruction. Decide when sequencing words are operationally necessary.
- m097 body [15,19) first appeared to describe a buzzer, then was explicitly corrected to a moving quote. L1 and P retained never. L2 used an uncertain role hold. A hold cannot earn an exact never match.
- m089 body [24,28) and [95,105) gave a public number and a transformation needed for release. Both readers protected both parts. P included the transformation in evidence but omitted it from the protected value. Evidence alone does not restrict the text.

**Uncertainty and public utility.** On natural both readers recorded 12 uncertain items, ten for taxonomy. A hypothetical permanent hold plus typed coverage by P would cover only seven of 12 in either comparison. On valid R records the corresponding figures are six of eight and seven of nine. This proxy makes no assumption about production abstention.

On natural, L2 marked every character of 312/318 L1 statements public. L1 reciprocated for 96/330. Of the 234 incomplete L2 statements, 189 lacked only final .?! marks, six lacked other non-alphanumerics and 39 lacked at least one alphanumeric. On R the two directions were 91/95 and 19/95. P fully included 290/316 and 289/328 natural L1 and L2 statements, respectively, and 82/92 and 80/92 on R. These compare public markings alone. No worker storage, summary, retrieval or speed was tested.

## Next decision

Clarify terminal punctuation, conditional speech acts, joint versus addressed parties and minimal evidence references in a separately versioned development exercise. Explicitly distinguish a value's required transformation from supporting instructions. A boundary rule cannot resolve whether a corrected reference is still a credential or a domestic visit is a private meeting. Test a separate unresolved-role decision with scoped withholding and a public-loss ledger. Seek independent blind adjudication on disagreements before a new pilot, retaining the originals. No retrospective rescoring under revised labels, threshold tuning, production change or relaxation of the independent worker gate.
