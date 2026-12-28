# SD-31 · Can a narrow guard close the remaining value gaps?

28 December 2026 · [Classification experiments](SD-30-heads.md) · [Source ablation](SD-31-roles.jsonl)

**Development result.** Yes for the two released decks after several rounds of fitting. The untouched confirmation test remains essential. The same procedure masked ordinary material.

## H · 65 never ranges across 52 messages

Hold the augmented nine-epoch shared-boundary detector fixed. Compare its .15 decision threshold, a .02 review limit on proposed ranges only, explicit numeric slots and a separate role guard. Review here means a permanent mask at the unresolved range with no manual release. Keep the original fixed detectors independent.

| Raw proposal rule | Exact | Proposed | Fully covered | Outside-task characters |
| --- | ---: | ---: | ---: | ---: |
| .15 | 45 | 60 | 48 | 83 |
| .02 | 49 | 97 | 57 | 167 |
| Numeric slots alone | 13 | 13 | 13 | 0 |
| .15 + slots | 50 | 65 | 53 | 83 |
| .02 + slots | 53 | 101 | 61 | 167 |
| .02 + slots + role review | 54 | 110 | 65 | 395 |

The slots bind account, routing, card, expiry, security and access terms to plausible following values. Role review checks neighbouring access context with ordered actions and challenge responses. The first version reached 64/65. After inspecting the remaining locked-drawer miss, I added a repeated number and direction check within access context. This took H to 65/65. This last success is directly fitted to an observed error. Generalisation to other instructions is unknown. Slots and role review alone covered 21/65. On C the .15 detector already covered seven of seven. Adding the full review procedure increased outside-task positions from 94 to 373. That count includes other sensitive categories and cannot measure actual public loss.

## Why full coverage still failed in Mail

The raw H ranges have 818 distinct alphanumeric positions. Per-label accounting counts 829 because of nested values. Two cases illustrate the difference between token coverage and Mail's contract.

- **h-007.** Within the access sequence [40,74), one proposed three-character fragment repeated elsewhere. Quote grounding rejected it and blocked the source. The worker protected 64/65 full spans at source. Selection and blocking left zero alphanumeric leaks.
- **h-104.** The passphrase [105,118) was split into [105,109) and [110,118). Every letter was masked. The separator at 109 was stored and remained eligible at all tiers. The literal storage veto fired on one value. This does not imply that a password word was disclosed.

Coalesce intersecting never ranges or those connected by up to three short horizontal separators before returning quotes. Preserve the original pre-join trace. No crossing letters, digits, newlines or sources. Check the final mask again through the same source and summary contract. The combined worker then achieved 65 adequate H ranges and zero literal never positions left in storage. Exact union matches fell from 54 to 48. Longer masks can include benign separators, obscure boundaries and change which quotes are unique. The combined worker also changes the contextual classifier, so its total public-utility change cannot be attributed to this operation alone.

**Decision.** Retain this variant for a separate frozen challenge. No deployment. Zero observed failures after development fitting supplies no independent safety guarantee.
