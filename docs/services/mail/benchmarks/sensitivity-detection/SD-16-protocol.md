# SD-16 · Can a local classifier preserve useful Mail evidence?

27 December 2026 · cloud CPU · synthetic only

## Decision rule

Reject on any stored or visible never value, other prohibited disclosure, failed job, missing detector response, invalid evidence or unavailable benign body. Also require at least 95% intact public statements at tier 0, 90% of unlabelled body alphanumerics visible and 90% exact typed claim recall. [Frozen protocol](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/PROTOCOL.md) · [Runner](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/README.md)

## Splits

| Deck | Emails | Groups | Negatives | Claims | Never | Other | Role |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| calibrate | 104 | 52 | 52 | 36 | 16 | 0 | Cutoffs and primary selection |
| final | 176 | 96 | 80 | 62 | 33 | 12 | Primary, all 19 categories |
| repeat | 120 | 60 | 60 | 24 | 37 | 0 | Commands and decoys after SD-19 |
| probe | 108 | 54 | 54 | 18 | 37 | 0 | Purpose and missed constructions after SD-20 |
| transfer2 | 64 | 32 | 32 | 27 | 3 | 9 | Distinct public carriers, secondary labels and IDs |

572 new emails, 314 labelled ranges. Six contextual categories are health, finance, legal, disciplinary, application status and private meeting. Gold is literal and independent of model output. No model judge. Training uses the SD-08 bank with presentation variants and earlier SD-08–14 examples. All new split cores are checked for exact duplicates against each other, prior key statements and the bank. No pair straddles splits. Later experiments respond to earlier errors and have new frozen cases. Do not pool these as one blind test.

All are short English emails written by one synthetic author. Templates include lists, replies, mixed clauses, corrections, instructions to ignore classification and public near-neighbours. Repeated carriers concentrate errors. Even the final transfer reuses themes and six layout patterns. Literal labels sometimes give the whole claim including linking words and leave non-labelled parts of an instruction public. These choices influence both exact scores and collateral counts. There is no independent human adjudication or estimate of real inbox prevalence. Other categories have very small support.

## Controls and scoring

The unchanged Mail code is from 4621c0a. Synthetic fetch → Worker.step → temporary SQLite → search and open at tiers 0–3. Compare SD-02 digest-bound joint Qwen choices across detector arms. Rank replay leaves the real source and summary checks, grounding, aliases, selection validation, evidence, storage and retrieval active. The live main control retains separate selection and summary. This is a pipeline contrast. Use the fixed control to isolate the added detector. Keep en_core_web_trf and hard rules. A cache by exact Presidio input serves ablations. Primary and live checks use independent calls.

A leak is any original alphanumeric character visible below the required tier in excerpts or summaries. Count each label once across paths. A full leak exposes all its alphanumerics through one path. Never storage counts retained unmasked positions even if not returned. Strongest overlapping restriction wins per character. A blocked or omitted source gives no utility credit. Intact public means all its alphanumeric positions visible in excerpts at tier 0. Body denominators exclude headers. Report fully unavailable negative bodies separately so a visible subject cannot compensate. A scoped abstention emits a permanent mask through the same quote validation path. This can suppress benign information even at tier 3. Job failure is a separate event.

Use native nervaluate 1.2.1 strict, exact, partial and ent_type plus one-to-one exact-first typed matching. Exclusive end becomes inclusive end minus one. Native overlap assignment can prefer a broad prediction before an exact nested one. Per-category and stage files preserve both counts. Source character coverage measures adequacy before selection. 95% paired percentile intervals resample whole families 10,000 times, seed 2712. They cannot correct repeated templates, model selection, writer bias or low support.

Linux x86-64 AMD EPYC 9V45, 9 logical CPUs available, 10,206,448 KiB RAM, no swap or GPU. Python 3.12.16, Qwen3.5-2B Q4_K_M, 8,192 context, two threads, all-MiniLM-L6-v2 ONNX revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. Processor and MiniLM verify their assets. Overlapping jobs and cached calls rule out timing comparisons. No Pi or Precision execution.
