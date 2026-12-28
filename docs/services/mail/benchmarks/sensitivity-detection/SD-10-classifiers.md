# SD-10 · Classify claims separately from exact values

26 December 2026 · [Data and protocol](SD-08-design.md) · [25 variants](SD-10.csv) · [Worker test](SD-11-worker.md)

**Hypothesis.** Freezing the boundaries before classification may recover personal claims that an entity head shortens. A fixed boundary can still include unrelated words or miss implications across statements.

## Setup

Split Mail sources at newlines, sentence punctuation and semicolons. Preserve original coordinates. Run six claim decisions per unit, with overlapping labels allowed. The 32 development emails contain 96 units and 18 positive labels. Choose one global cutoff per variant from 25 values by exact micro F2, then choose each checkpoint's variant on development. Inspect 546 units in 96 fresh messages with 68 contextual labels. All 68 reference claim boundaries coincide with candidate units. This favours classification. Compare span controls using the SD-03 19-label schema, threshold 0.30 and Mail grounding. Measure exact first, with one-to-one matching.

- Train six class-balanced logistic regressions on frozen MiniLM embeddings, C = 18. Four prefix conditions on 96 authored examples give 384 rows, including 96 negative rows. The nearest-positive baseline scores each category by its maximum cosine similarity. No model-generated labels.
- Run GLiNER2.5 Small and Base via native multi-label classification with short names or descriptions. Run [GLiClass Edge](https://huggingface.co/knowledgator/gliclass-instruct-edge-v1.0) and [Base](https://huggingface.co/knowledgator/gliclass-instruct-base-v1.0) via the upstream multi-label pipeline. Include a public class and retain all six independent private scores. Try fixed, length-matched random and MiniLM-retrieved demonstrations, eight per target. The random control excludes retrieved examples.
- Run [DeBERTa NLI xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) and [small](https://huggingface.co/cross-encoder/nli-deberta-v3-small) on each premise and six explicit hypotheses. Read entailment probability from the checkpoint's class map. All four new cards declare Apache-2.0. Stored tensor counts are 32.7M and 186.5M for GLiClass and 70.8M and 141.9M for NLI. See [pinned assets](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/fetch.py).
- Disable encoder truncation and reject over 512 tokens, incomplete rows, missing labels and invalid probabilities. Inject a long input with a final marker for every non-MiniLM variant. All rejected it. Fresh maxima including schema or examples were 268/247 tokens for GLiClass Edge/Base, 107 for both GLiNER encoders and 66 for NLI. MiniLM pools overflow windows. Base emitted an upstream tokenizer regex warning. Results apply to the pinned implementation.

## Model alone, six claims

TP counts require the right boundaries and label. Under counts labels with at least one alphanumeric character below the required protection, even if a smaller span was found. A different label can supply sufficient restriction. These are source checks before publication.

| Development choice or control | Predicted | TP | Precision | Recall | F1 | Under / 68 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MiniLM linear | 88 | 56 | .636 | .824 | .718 | 10 |
| GLiClass Edge, contextual descriptions | 141 | 14 | .099 | .206 | .134 | 39 |
| GLiClass Base, short names | 97 | 46 | .474 | .676 | .558 | 18 |
| GLiNER Small, descriptions | 68 | 38 | .559 | .559 | .559 | 24 |
| GLiNER Base, descriptions | 147 | 54 | .367 | .794 | .502 | 12 |
| NLI xsmall | 142 | 52 | .366 | .765 | .495 | 14 |
| NLI small | 101 | 34 | .337 | .500 | .402 | 22 |
| GLiNER Small, span | 96 | 3 | .031 | .044 | .037 | 61 |
| GLiNER Base, span | 24 | 0 | 0 | 0 | 0 | 68 |
| MiniLM + GLiNER Base classifiers | 183 | 62 | .339 | .912 | .494 | 4 |

The two span heads also found 25 and 12 partial typed claims respectively. For the 77 other labels the Base entity head recovered 47 exactly plus nine partial matches across 138 predictions. Neither entity head adequately protected any of the 16 secrets alone. Use different evaluation targets for values and claims.

## Stress checks

**Context.** Giving MiniLM the subject and neighbouring units reduced exact hits from 56 to 44 and raised proposals from 88 to 136. For xsmall the change was 52 to 45 and 142 to 309. Adjacent facts can be useful to interpret a denial but can also be assigned to the wrong target.

**Demonstrations.** At the same 0.50 cutoff GLiClass Base descriptions alone proposed 32 labels with 22 exact. Fixed examples gave 574/42, matched random 919/38 and retrieval 786/52. Even with independently fitted cutoffs retrieval gave 483/52. All three Edge demonstration variants marked every one of 8,830 public source characters at the fitted cutoffs. This explains their zero under-protection on contextual labels.

**Calibration.** A conventional 0.50 control for MiniLM gave 52/56 exact on fresh, F1 .839. It lost four exact claims relative to the 0.35 development choice. The common-cutoff comparison was added after observing saturation. Keep the original threshold and test both separately on new pairs.

**Shift.** On the earlier 38 messages GLiClass Base recovered 23/29 claims in 37 predictions, MiniLM 23/29 in 48. Across the original 300 pool MiniLM recovered 164/190 in 387 predictions. The contextual MiniLM variant recovered 107 in 988. The overlapping sets cannot be pooled.

**Decision.** MiniLM merits a low-cost reference position. GLiNER classification contributes recall. GLiClass Edge and naïve concatenation have poor specificity here. Do not generalise the ranking to unseen mail or an expanded taxonomy. New labels require new hypotheses or synthetic examples and independent checks.
