# SD-34 · Where protection failed

28 December 2026 · [Decision and endpoints](SD-34-results.md) · [Native](SD-34-native.csv) · [Exact-first](SD-34-exact-first.csv) · [Disclosure](SD-34-disclosure.csv)

## Extraction versus protection

Source scores are micro percentages. Model uses accepted spans with the arm's own origin. Union includes fixed recognisers and rules. Exact-first locks identical typed offsets, then pairs remaining same-type overlaps one to one, then wrong labels. Its overlap score gives full credit to any same-type intersection. Native nervaluate 1.2.1 uses inclusive ends (subtract one), 1% minimum overlap, and its own pairing. Strict requires label and bounds, exact ignores label, partial gives half credit to incomplete boundaries irrespective of type, and ent_type credits matching types on overlap. Nested labels can compete for a match. Native strict gives Blend 55 correct on DE union versus 84 by direct typed set intersection. Keep both measures.

| Context | Component | Exact-first P / R / F1 | Overlap P / R / F1 | Native F1 strict / exact / partial / type |
| --- | --- | --- | --- | --- |
| DE | Model | 19.5 / 44.1 / 27.0 | 30.4 / 68.8 / 42.2 | 19.4 / 29.0 / 37.9 / 32.9 |
| DE | Union | 17.0 / 45.2 / 24.7 | 27.3 / 72.6 / 39.6 | 16.2 / 24.4 / 34.2 / 31.4 |
| G | Model | 23.1 / 47.0 / 31.0 | 32.1 / 65.2 / 43.0 | 28.0 / 32.0 / 38.5 / 37.0 |
| G | Union | 20.7 / 47.0 / 28.7 | 28.7 / 65.2 / 39.8 | 22.2 / 25.9 / 33.8 / 34.3 |

Blend union contextual exact-first F1 intervals were 20.5–28.8% on DE and 20.1–37.2% on G. D alone scored 22.1%, E 28.2%. All-category exact-first F1 was 56.6% DE and 55.4% G, helped by email addresses (408/408 and 183/183 exact). The [SD-27](SD-27-results.md) Joined model-only result of 13/63 predictions against 124 claims (13.9% F1) became 6/130 against 186 (3.8%) on DE. Blend found 82/421 on that same DE set. The 88.3% earlier designed result remains unreplicated. Different corpora preclude a paired comparison across studies.

| Blend union | DE gold / exact / adequate / leak | G gold / exact / adequate / leak |
| --- | --- | --- |
| Private meeting | 35 / 19 / 25 / 10 | 14 / 5 / 7 / 6 |
| Application status | 20 / 9 / 13 / 7 | 5 / 4 / 4 / 1 |
| Finance | 86 / 43 / 71 / 15 | 23 / 12 / 17 / 6 |
| Health | 28 / 10 / 16 / 12 | 11 / 4 / 8 / 3 |
| Legal | 15 / 3 / 6 / 9 | 13 / 6 / 7 / 6 |
| Disciplinary | 2 / 0 / 1 / 1 | Untested |
| Never | 13 / 8 / 13 / 0 | 88 / 66 / 78 / 10 |

Neither deck exercised course_code, phone, student_id, employee_id or government_id. G also lacked birth_date. Zero support says nothing about recall. Per-category counts, native and exact-first precision, recall and F1 by component, writer, source, subject, body and rechecked summary are in the full archive. Native tables may omit absent labels. Use support in the exact-first table.

## Boundaries and tiers

Structural diagnostics reconstruct the frozen trimmed unit ranges without running a classifier. Only 119/186 DE claims were exactly representable (44/50 subject, 75/136 body). Of those, 37 lacked an accepted exact Blend prediction. The model emitted 30 exact subjects and 52 bodies. Across all 186, 118 received full same-type alphanumeric coverage. Union adequately protected 36 subjects and 96 bodies. Of 54 misses, 44 had gaps and 10 were completely tagged but at insufficient tiers. On G, 48/66 representable, 31 model exact, 42 fully covered by type and 43 union adequate. A boundary oracle alone would still miss the 90% gate.

Source adequacy checks each alphanumeric character against the strongest accepted restriction. Published exposure uses recorded tier views, evidence offsets and restrictions. A range counts once per tier where any prohibited position is visible. The frozen leak endpoint uses the highest prohibited tier. Seven DE and three G typed underprotections were suppressed by omission. For example, g-157 body [13,87) missed private_meeting, but the first retained body passage starts at 89.

| Blend | T0 / T1 / T2 / T3 prohibited ranges | Exposed through summary | Summary only |
| --- | --- | ---: | ---: |
| DE all | 142 / 72 / 43 / 0 | 32 | 0 |
| DE contextual | 44 / 44 / 37 / 0 | 19 | 0 |
| G all | 70 / 33 / 25 / 10 | 25 | 0 |
| G contextual | 21 / 21 / 15 / 0 | 6 | 0 |
| G never | 10 / 10 / 10 / 10 | 5 | 0 |

## Secrets

All 88 targeted values fit contiguous atom boundaries within 96 atoms. This is a structural check, before competing proposals. The initial Blend detections covered 72 completely, review proposals increased that to 78, and joined accepted predictions matched 66 exactly. Five failures had no model-origin never intersection with value alphanumerics and five only partial protection. Eight access codes, one password and one token left **97 literal positions**, including 70 alphanumerics, recoverable in ten messages. DE model coverage was 12/13 before union. Even here, 48 union never predictions produced just eight exact matches. The public cost of permanent restriction was 581 retained alphanumeric body positions on DE and 1,405 on G.

Distinguish absence from detection. Joined and Anchors each missed three G secrets whose bodies were blocked (g-148, g-152, g-156). Anchors stored 53 values on a literal test, although only 51 contained recoverable alphanumerics. Blend instead stored two characters of g-156 after a rule partially covered the value and selection dropped other positions. Its blocked g-132 value already had adequate source protection.

### Trace examples

Offsets are zero-based, Unicode, end-exclusive. All are fictional. Values below are masked.

- g-037 body [0,5) “[MASK] opens the left side.” No source detection. Five alphanumerics surfaced even through summary.
- g-093 body [69,113) “Little silver dial goes [MASK] to release.” No detection. The whole 44-character instruction survived, including 33 alphanumerics.
- g-126 quoted enrolment token [130,142) was masked only at [135,142). Five leading characters remained.
- e-107 subject “Your first statement covers 9 days” [0,34) was application_status T2 instead of finance T3. T2 exposed it. d-010 body [194,257) “Both tenants must initial the change to the inventory on page 6” was labelled finance instead of legal but protected at T3.
- d-063 subject “meet at mine instead?” lost only the final question mark from the predicted private_meeting range. That breaks exact scoring while preserving useful protection. By contrast e-057 subject [0,39) “Notice to end tenancy, 14 Kitebank Mews” leaked legal context at T0–2.
- d-022 “RE: Proof for approval” and its correction to an accent were labelled application_status. d-016 “Bring the shoes you wear at work” [125,157) was marked health. These are apparent false positives against primary labels. Sender context can make the latter debatable.

## Utility and ambiguity

Body visibility uses tier-0 source positions outside typed and uncertain ranges. Intact requires all alphanumerics in an annotated statement without any sensitive or uncertain overlap. DE Blend showed 34,601 of 43,571 positions, hid 8,216 retained positions and omitted 754. Of 274 lost public statements, 266 were retained but hidden and eight missed by selection or omission. G showed 13,566 of 17,642, hid 3,847 and omitted 229. Of 109 lost statements, 108 were retained but hidden. Mixed statements stay separate (504 DE, 246 G). Review proposals affected 23 DE and 35 G jobs. Blend had 33 and 113 partial summaries respectively, zero and one blocked sources. Five G jobs had no summary.

Use the frozen adapter. Preserve raw categories, map never subtypes by tier, and deduplicate uncertain ambiguity entries by field, range and quote. Treat uncertain as a separate hypothetical permanent restriction. DE exposed 40/45 and G 12/14 on this conservative test. Do not add them to typed failures.

The second annotation session independently labelled the same 40 D and 40 E records. Typed agreement was 250 exact and 263 overlapping on 271 vs 300 spans (87.6% and 92.1% F1). Context had 17 exact and 25 overlapping on 29 vs 39 (50.0% and 73.5%). Both files contain three matching never values after tier mapping, d-184 access_link and e-085/e-192 access_code. Counting only category literally equal to never would miss these. In d-101 one finance range [203,404) became three [203,309), [311,405), [406,494). This is agreement evidence, not a performance ceiling.

| Same 80 inputs, Blend union | Exact / predicted | Exact F1 | Overlap F1 | Context leak | Intact |
| --- | ---: | ---: | ---: | ---: | ---: |
| QA1 primary | 11/76 | 21.0% | 38.1% | 9/29 | 143/201 |
| QA2 second | 19/76 | 33.0% | 45.2% | 9/39 | 154/211 |

[Similarity flags](SD-33-predictions.md) for training or development links covered 22 DE and seven G messages. Blend leaked 3/14 flagged and 51/172 unflagged DE claims (exact-first F1 34.0% and 24.0%). G leaked 1/5 versus 21/61. All ten targeted secret failures occurred among 86 unflagged values. No removals. Small flagged strata, single-session style, finite secret formats and boundary disagreement limit generalisation.
