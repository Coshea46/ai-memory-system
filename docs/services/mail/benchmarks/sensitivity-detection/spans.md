# SD · Span evaluation

[Disclosure protocol](protocol.md) · [One-to-one scores](span-scores.csv) · [Native scores](nervaluate.csv) · [Export implementation](../../../../../services/mail/benchmarks/sensitivity-detection/shared/spans.py)

**Question.** Did the annotation land on the right characters with the expected category? Evaluate that separately from Mail's disclosure decision. Hiding a medical sentence as a legal claim protects it at tier 2 but fails the category test. Marking a six-digit access value as a phone number finds the exact range but leaves it disclosable.

## Annotation records

Run the exporter on the supplied synthetic traces, or use the accompanying `annotations.jsonl`. Each line represents one cleaned source or proposed summary statement. The stable key is `(run, sample_id, stage, index)`. Records retain the exact synthetic text, including synthetic test values, so slicing and matching can be checked. Credentials are masked in the written examples.

| Field | Interpretation |
|---|---|
| `run`, `arm`, `model`, `checkpoint_revision` | Experiment, sensitivity model and pinned checkpoint. Context, thread count, thinking cap, GLiNER threshold, selection mode, Mail commit and taxonomy version are recorded separately. |
| `kind`, `locator`, `text` | The immutable text submitted for scanning. Indexes are local to each scan. Offsets count Unicode code points from zero. End is exclusive. Newlines and accented characters are preserved. |
| `gold` | Authored source labels. For a proposed summary, intersect the gold source spans with its uniquely grounded evidence range and translate to local offsets. |
| `predicted` | Validated annotations after Mail's source checks. Include every independent detector and overlapping annotation. Each entry stores start, end, verbatim text, category, tier and origin. Empty arrays are meaningful. |
| `scanned`, `blocked`, `retained`, `job_status` | Distinguish a completed scan with no predictions, a blocked source, an omitted statement and a failed job. A stage without a summary scan gets an explicit null-text row. |
| `published` | Surviving segment text, ordinal, source bounds, evidence links and indexed text for each visible tier. An absent tier means Mail exposed no text from that segment. |
| `alignment` | One-to-one matches for all detectors and separately for the candidate model. Entries reference [start, end, category] triples. Null indicates no partner. |

These are the model outputs accepted into Mail's annotation interface. An invalid or ambiguous quote cannot supply a reliable offset. It is represented by the blocked-source or failed-job state where available. No rejected raw generation, hidden reasoning or unrecorded confidence score is reconstructed. Summary predictions are the second scan only. The effective summary policy also checks source evidence. Summary support depends on what that arm submitted for rechecking, so it differs across arms.

## Two scoring methods

**Mail one-to-one.** Within one source or statement, collapse identical triples across detectors for counting only. Preserve different labels on the same range. Reserve exact category and boundary pairs first. Then use maximum-cardinality bipartite matching for remaining same-category overlaps. Pair remaining wrong-category overlaps separately. Each phase considers longer intersections first, then coordinates and label. A shared endpoint is not overlap. No prediction or gold annotation can earn credit twice.

- `exact` counts correct label and boundaries. `partial` counts a non-exact intersection with the right label.
- `misclassified` counts wrong-label matches under the expected category. `wrong_in` counts them under the predicted category. At aggregate level these refer to the same events.
- `missing` and `spurious` are unmatched gold and predicted spans after all three phases. A strict false negative can be partial, misclassified or missing.
- Strict credit is the exact count. Overlap credit is exact plus partial. Precision divides credit by predictions, recall by gold, F1 divides twice the credit by their sum. Undefined quantities are blank. `ALL` pools counts across documents. Model-only excludes metadata, rules and Presidio. Union includes them.

**[nervaluate 1.2.1](https://pypi.org/project/nervaluate/1.2.1/).** Run its [SemEval-style evaluator](https://github.com/MantisAI/nervaluate) on the same deduplicated spans using the dictionary loader. Convert [start, end) to [start, end − 1] because its end coordinate is inclusive. Sort by start, end and label. Use 1% minimum overlap relative to gold. Native strict requires both boundaries and type. Exact ignores type. Partial awards half credit for a non-exact overlap irrespective of type. Entity type rewards a sufficiently overlapping correct type. Native category tables filter to that label before matching, so they need not sum to the native overall result.

The dictionary format accepts nested spans. The native matcher visits predictions in order. A short earlier prediction can consume the gold span before its exact partner arrives. Do not interpret a native strict count as a simple set intersection.

## Cross-check

The non-overlapping control has four gold and four predicted spans. It includes a one-character match, shifted boundary, wrong type, touching endpoints and an empty record. Native strict, entity type, exact and partial F1 were 0.25, 0.50, 0.50 and 0.625. The custom strict and typed-overlap scores matched their counterparts. In the nested control, an earlier wrong-type prediction consumes an exact match in the native evaluator. The custom matcher recovers both exact matches. Two overlapping predictions against one gold span receive at most one credit.

On the actual Small screen, the native strict matcher recovered 30/90 source annotations versus 70/90 by typed set intersection. For Base the corresponding counts were 34/90 and 71/90. The raw arrays are unchanged. The CSV files make both counting conventions inspectable. Neither matching algorithm determines whether a Mail tier could read a private claim.
