# SD-25 · Can private qualifications be linked selectively?

27 December 2026 · [freeze](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/focus/freeze.md)

**Question.** Can the classifier protect a weak second unit without hiding the next unrelated instruction?

24 new pairs, 48 emails and 43 contextual ranges. Some controls deliberately retain a private first sentence followed by public text. Cases include denials, speaker and quote changes, mixed labels and same-topic public decoys. Keep the same SD-22 anchors, access logic, bounded selection and policy. Compare unconditional propagation within a source and inferred speaker turn with a selective single-step bridge. Selective requires an existing claim, a referring continuation and category evidence or an anaphoric change. It skips explicit topic resets and incompatible predicted categories. Neither method chains newly added spans. Existing predictions remain active.

| Arm | Exact claims / 43 | Exposed labels | Exposed in full | Private follow-ups visible¹ | Public follow-ups intact¹ | All public intact / 55 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 1 | 42 | 42 | 23 | 19 | 53 |
| SD-22 anchors | 28 | 8 | 3 | 5 | 10 | 40 |
| Unconditional carry | 33 | 3 | 3 | 0 | 6 | 33 |
| Selective | 32 | 5 | 3 | 2 | 10 | 40 |

¹ Secondary tier-0 diagnostic over the first sentence or conjunction break in each authored target. 24 private and 24 public follow-ups. Visible means any alphanumeric and intact requires all. Each was retained. Primary exposure uses all forbidden tiers on the original gold.

Selective removed three partial leaks relative to anchors, −7.0 percentage points with a 95% paired interval from −15.0 to 0. No reduction in fully exposed claims. Public alphanumerics fell from 1,413 to 1,388 of 2,298. Unconditional carry reduced that to 1,038. Both methods inherited upstream decisions that already affected unrelated content. A speaker barrier on a new bridge cannot undo an earlier broad prediction.

Two real failures remained on the positive side. In links-18-0 the panel's finding was not linked to the investigation. In links-20-0 the inability to read the screen was left visible after a vision complaint. The other three leaked labels were in controls that also contained private claims. Policy labels on superficially similar follow-ups deserve care. For example links-06-1 treats the postal return of a leaflet after a biopsy mention as public, a disputable boundary.

**Decision.** Keep selective linking as a research feature. Blanket carry suppressed unrelated content and neither cross-sentence policy met the safety gate. Test speaker segmentation before the original classification pass if work continues.
