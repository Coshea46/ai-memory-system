# SD-09 · Change what Qwen must generate

26 December 2026 · [SD-07 diagnosis](SD-07-diagnosis.md) · [Design](SD-08-design.md) · [Counts](SD-09.csv)

**Decision.** Pre-indexing bounds the mask. It does not reliably tell Qwen which unit or category to choose. No Qwen sensitivity variant progressed to live disclosure trials. Qwen still supplies the paired selector in [SD-11](SD-11-worker.md).

## Controls

Keep Qwen3.5-2B Q4_K_M, llama-cpp-python 0.3.38, 8,192 context, two CPU threads, greedy direct answers and a 1,536-token answer limit. Keep six claim categories available for every prompt. Allow multiple category pairs per statement. Use the same unit offsets as the encoders. For demonstrations, draw eight independent training examples from a fixed list, MiniLM nearest neighbours or a seeded random control from outside those neighbours matched approximately on character count. No filtering of target categories. Record only final outputs.

## Development screen

Eight claim messages contain six positive labels and two negatives. Joint zero-shot returned 3 exact out of 10 predictions. Repeating the same decision one source at a time returned 1/12. Fixed examples gave 2/2, random 3/5 and retrieval 2/7. Reindexing each source changes context and IDs, so the comparison cannot isolate chunk size alone.

Separate exact-value quoting used an explicit eight-category schema and an instruction to copy only the value. On six development and four earlier messages there were 12 target values. Every joint and per-source response was a valid empty list. No unresolved quotes. These trials cannot explain earlier whole-line answers by chunking alone. In the original SD-07 collection case this narrower formulation simply found nothing.

Choosing access IDs from candidates gave three exact hits on six development secrets. The positive and negative example pair reduced this to zero. Both versions missed the single secret in four earlier probes. Retain the simpler ID control on fresh.

## Fresh pre-publication results

96 messages, 68 claims. Negatives here are the 32 messages without a contextual claim. They may have exact values. Report successful calls separately. Two zero-shot failures had one reference each. A targeted repeat on fresh-16-0 and fresh-25-0 reproduced model_output_limit at the 1,536-token cap in both cases. Include both in the attempted denominator when assessing readiness.

| Output and examples | Failed | Predicted | Exact / scored | Precision | Recall | F1 | Negatives flagged |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| ID pairs, none | 2 | 128 | 32/66 | .250 | .485 | .330 | 8 |
| ID pairs, fixed | 0 | 39 | 18/68 | .462 | .265 | .336 | 0 |
| ID pairs, random | 0 | 47 | 19/68 | .404 | .279 | .330 | 0 |
| ID pairs, retrieved | 0 | 71 | 21/68 | .296 | .309 | .302 | 13 |
| Ordered names, random | 0 | 127 | 21/68 | .165 | .309 | .215 | 7 |
| Ordered names, retrieved | 0 | 125 | 27/68 | .216 | .397 | .280 | 6 |

**Index effect.** Of 130 raw zero-shot pairs, 69 repeated the same integer for the unit and category. The corresponding count was 8/71 with retrieval. This observation motivated a new control. Require exactly one category name or public per input, preserving order. This removes integer generation but prevents overlapping category outputs. Zero-shot then labelled 23 of 24 development units sensitive, including both negatives. Fixed got only one exact. Random and retrieval each got four exact with no negative flags on development. Their fresh comparison is exploratory. The mechanism behind repeated indices is unresolved.

**Length check.** Mean random/retrieved prompt lengths were 311/305 tokens for pairs and 286/285 for names. Largest accepted prompt was 471 tokens. Mean final output was 4.5/5.8 characters for random/retrieved pairs. A short empty list is cheap to emit but gives no evidence of coverage.

**Secrets.** The fresh candidate rule offered at least one choice in 26/96 emails. Qwen selected 11 spans with two exact matches out of 16 secrets. Four of 80 emails without secrets were flagged. The broad candidate generator contained all 16 exact ranges. The loss on this split is in selection. See [SD-12](SD-12-access.md) for candidate failures on new wording.

**Limits.** The same small development subset drove early stops. Geometry was favourable because gold claims aligned to units. A mask limited to a wrong pre-indexed statement still hides public text. The two output formats also differ in constraints and overlap support. A causal attribution to numeric IDs or retrieval alone would exceed these data.
