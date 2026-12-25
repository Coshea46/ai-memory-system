# SD-03 · Zero-shot sensitivity detection

[Decision](README.md) · [Protocol](protocol.md) · [Five examples](examples.md) · [Category counts](categories.csv) · [Schema](../../../../../services/mail/benchmarks/sensitivity-detection/shared/labels.json)

**Hypothesis.** A boundary extractor can replace both Qwen sensitivity calls, preserve the privacy of whole claims and recover exact spans without an autoregressive answer.

**Decision.** Reject both tested checkpoints for Mail. The failures include complete, intelligible disclosures and two stored secrets. A lower threshold might capture more entities. That would still leave the question of how much surrounding text must be protected.

## Method

Keep the SD-02 selector, Mail rules, Presidio and publication path. For the paired 22-message screen, freeze one live Qwen selection per message with the original 8,192-token context and two threads. Replay those exact selections against matching parsed sources. Run every GLiNER call live, including the independent summary scan. Repeat with all models live on three fresh messages.

Use the [Small](https://huggingface.co/fastino/gliner2.5-small-v1/tree/b5d42bf7dc7d01c40304ae4ed43c2f13c325a75b) and [Base](https://huggingface.co/fastino/gliner2.5-base-v1/tree/07d99c0ba5d15cb3b24e0a236fa99bdd4ef87a5c) English checkpoints. The model cards describe 74M and 194M parameters respectively. Both carry Apache-2.0. Load through [AutoExtractor](https://github.com/fastino-ai/GLiNER2) on CPU with gliner2 2.2.2, Transformers 4.57.6, PEFT 0.22.0 and Torch 2.10.0+cpu. The loader reported legacy special-token metadata and applied its compatibility normalisation. Verify the boundary architecture and local file digests.

- Describe every taxonomy category. Use one 0.30 confidence threshold, chosen to favour recall. No calibration or threshold sweep.
- Scan a complete source at a time. Allow overlapping predictions. Require character offsets, confidence, valid labels, a literal source slice and Mail's unique-quote check. A repeated phrase cannot be relocated. No model can subtract a Presidio or rule span.
- Use a conservative 512-token encoded-input ceiling including schema. Reject an oversized source before inference. The encoder config lists 512 positions and the extractor config lists a larger word limit. This gate restricts coverage beyond the screen. It is not a claim about the model's maximum supported length.

## First round

| Measure | Small | Base |
|---|---:|---:|
| Published | 22/22 | 22/22 |
| Exact source matches | 70/90 | 71/90 |
| Extra exact-span predictions | 118 | 64 |
| Gold spans exposed | 17/90 | 19/90 |
| Fully exposed, alphanumeric positions | 11 | 15 |
| Emails affected | 15/22 | 15/22 |
| Private contextual claims exposed | 14/15 | 15/15 |
| Never values stored | 2/4 | 2/4 |
| Summary exposures | 4 | 11 |
| Negative emails with over-redaction | 3/4 | 2/4 |
| Unlabelled retained characters hidden at tier 0 | 260/3,173 | 192/2,967 |
| Useful statements selected | 44/45 | 43/45 |
| Key statements summarised | 16/22 | 16/22 |
| Verbatim evidence | 51/51 | 50/50 |
| Source and summary sensitivity, median seconds combined | 1.57 | 4.83 |

These are complete detector-union counts. All 29 email-address labels were exact hits in both arms. Neither arm matched a full contextual claim with the expected category and boundaries. Base had fewer extra predictions but exposed more full spans. On the repeated rehearsal sentence, Base blocked a source because grounding was ambiguous. Suppression cost a useful statement.

**Examples.** Both exposed the full tumour sentence at tier 0. In the door message, the tier-0 display hid some text. Tier 3 still revealed the six-digit code in both passage and summary. Both retained the accented access phrase. The explicit IBAN and sign-in URL were masked. The same distinction matters for false positives. The fixed context rules restrict a tennis court and a loan exhibition regardless of what the model says.

## Independent confirmation

Both returned all eight useful statements. Both exposed all four labelled spans across the three fresh emails, including the entire HIV sentence at tier 0 and the keypad code at tier 3. Both hid the back room in the negative control. The exact checks passed for eight summaries per arm.

| Live cloud run | Small | Base |
|---|---:|---:|
| Load, seconds | 27.88 | 34.97 |
| Median loaded publication, seconds | 7.65 | 11.57 |
| Peak RSS, KiB | 3,808,856 | 4,382,188 |

Base's measured x86 process peak alone exceeds 4 GiB. Small leaves little room for a 4 GB machine's operating system, temporary filesystem, child and other services. Neither number predicts ARM memory. Both are a reason to require a measured container budget if quality ever passes.

## Other candidate considered

[GLiNER Multi PII](https://huggingface.co/urchade/gliner_multi_pii-v1) is an Apache-2.0 open-label alternative tuned on synthetic PII entities. Its focus overlaps existing entity coverage. The failures here concern whole medical, financial and personal claims and contextual access instructions. Another entity-only trial would need an explicit claim-coverage method and a separate memory case. No performance is attributed to this untested checkpoint.
