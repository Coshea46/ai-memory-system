# SD-29 · Independent supervision and split audit

28 December 2026 · [Design](SD-28-transfer.md) · [Split counts and hashes](SD-29-audit.jsonl) · [File registry](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/transfer/released.json)

**Question.** Can the models learn from ordinary correspondence with subjects, benign references and mixed claims, without using the earlier blind test for training?

## Release

Five new fictional batches. Each letter represents a separate no-history writer session and a separate blind annotation session of the same LLM. A/B/C were written without knowing the evaluation purpose. F/H were explicitly requested to include rare cases and plausible decoys. Keep those decks separate. SD-27 supplied the motivation only. No earlier messages, annotations or generated templates entered a new fit. Historical fitted controls retain their prior training history.

All ten JSONL byte hashes matched the coordinator and their manifests. All 1,360 message ids and all raw annotation and usefulness offsets round-tripped through Mail parsing. Unicode ranges are zero-based and end-exclusive. The sender is a composite parsed field. One invalid fictional mailbox local part in B needed a tolerant header constructor with the same exact round-trip check.

| Deck | Split | Received | Used | Observed groups | Context | Never | Uncertain | Useful ranges |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Natural A/B | train | 800 | 789 | 763 | 448 | 13 | 55 | 2,586 |
| Natural C | dev | 200 | 200 | 160 | 146 | 7 | 8 | 725 |
| Targeted F | train | 240 | 237 | 237 | 312 | 100 | 14 | 793 |
| Targeted H | dev | 120 | 120 | 120 | 58 | 65 | 19 | 437 |

### Leakage audit before fitting

Connected components use the same sender address or multi-word subject after case folding, stripping reply prefixes and normalizing punctuation. Also link exact and near-duplicate bodies. Record edges, author ids and membership per message. There were 19 sender and 56 subject links, no common sender address across splits. The first case-folded word-trigram screen found zero exact or near-duplicate bodies at Jaccard ≥ .65 or containment ≥ .85 with ten shared trigrams.

A broader raw-only screen compared all 332,800 train–dev pairs. Quarantine a training group on any digit-normalized subject collision, body MiniLM cosine ≥ .63 or normalized character 5-gram Jaccard ≥ .20. This found 15 pairs including three shared subject groups and similar check-in and kitchen scenarios missed by trigrams. Excluded 11 natural and three targeted training messages before training. Kept all development messages. These thresholds can exclude unrelated mail and miss paraphrases. The groups are observable proxies, with no privileged thread information or guarantee of independent human authorship.

### Gold QA

- Preserved raw categories, raw indices, quotes and uncertainty notes. Mapped never subtypes to Mail's single permanent category and uncertain spans to a separate diagnostic ledger. A/B/F repeated review spans in ambiguities. H had 19 additional review ranges there. C included prose notes. Validate the mirrored spans and keep prose separate. No model-driven relabelling.
- Used the supplied reviewed C file throughout. Prior independent QA expanded useful ranges from 30 to 725 and corrected one name. Mixed useful statements overlap sensitive or uncertain gold and are evaluated separately. The alphanumeric utility denominator excludes one emoji-only C range, reported separately in the job ledger.
- C has 44 contextual subject labels and 102 body labels. Disciplinary has zero natural training and C support. F provides 14 training examples and H has five. Classes with no training support are disabled for that fit.
- Boundary conventions differ. C has two contextual ranges ending in sentence punctuation out of 146, H has 41/58. A had 29/220, B 199/278 and F 0/326 before quarantine. Keep original punctuation. Compare emitting and omitting a terminal mark as model choices. A second annotator was unavailable, so there is no agreement estimate.

**Decision.** Use A/B for the first claim screen and F for secret values. Separately test pooled A/B/F supervision. Select thresholds on C for claims and H for secrets. Report the opposite deck separately as a transfer diagnostic. These are development estimates throughout.

[Continue to SD-30](SD-30-heads.md)
