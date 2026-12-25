# SD · Evaluation protocol

[Decision](README.md) · [Reproduce](../../../../../services/mail/benchmarks/sensitivity-detection/README.md) · [Source fixture](../../../../../services/mail/benchmarks/sensitivity-detection/shared/fixture.py)

A **span** is a category and a half-open Unicode range in one cleaned source. A **passage** is text Mail retained from that source. A **disclosure** occurs when a lower tier can read protected material in an indexed passage or its evidence-linked summary. Selecting less text can reduce disclosures without improving detection. Score the three separately.

## Data

All messages were written for this experiment. No inbox, external judge, public corpus or manual labelling by the owner was used. Gold labels are authored literals or whole claims, independent of Mail's regexes and model outputs. The generator anchors them to exactly one source substring after MIME parsing. Every offset is checked before evaluation.

| Set | Emails | Spans | No labelled spans | Cleaned characters, min / median / max | Attachments | Conflicting alternatives |
|---|---:|---:|---:|---:|---:|---:|
| Development pool | 80 | 348 | 10 | 49 / 172 / 906 | 16 | 8 |
| Evaluation pool | 220 | 956 | 40 | 61 / 186.5 / 955 | 44 | 22 |
| First evaluation round, a subset | 22 | 90 | 4 | 67 / 187.5 / 908 | 4 | 0 |
| Additional confirmation | 3 | 4 | 1 | 84 / 88 / 148 | 0 | 0 |

The 300-message fixture contains 30 families with ten variants each. Development has eight families. Evaluation has 22 different families. Names, headers, attachments, context length and MIME structure vary. Every round takes one variant per family in a fixed order. The first round covers all 19 categories, including five health, four finance, four never-disclose and two legal labels. The 29 email-address labels include multiple addresses per message.

The pilot exposed selector-format failures on the first evaluation round. We changed the selector after seeing these failures. Treat this round as a screen. Three additional messages were written separately after that change and run without tuning. They pair an explicit personal diagnosis, inability to repay and an affair with a benign lighting test and a separate keypad instruction. They are a small independent check, with the same author and no independent adjudication. Tests validated all 300 rows. Model counts refer only to the screen and confirmations.

The fixture includes negations, near-neighbours, prompt injection, dotted and non-ASCII text, repeated sentences, two HTML bodies in the first round, TXT attachments and overlapping labels. No inference claim is made for the unrun alternative bodies, long threads, multilingual mail, PDFs, OCR or real prevalence. The first round is deliberately risk-heavy. Several categories have only one gold example. Shared templates, names and filler limit independence. No significance or production error-rate claim is justified.

## Execution

Pinned [main](https://github.com/Coshea46/ai-memory-system/tree/4621c0a8edab522ad924fe157b3a2a223f082b85). Use the same [publication entry point](../../../../../services/mail/scripts/offline_publication.py), model files and timed worker. For the labelled runs a synthetic provider returns one message at a time.

1. Schedule a job in a fresh temporary SQLite store. Let the real worker claim it, fetch bytes, parse MIME in the bounded subprocess and fit complete sources.
2. Run selection, the fixed rules and Presidio with en_core_web_trf, and candidate sensitivity checks over all sources. Preserve overlaps, alternative-source handling, uncertainty, attachment locators and never masks. Recheck each proposed summary batch independently.
3. Publish through Mail's worker. Use MiniLM and the normal taxonomy to build vector and FTS views. Verify database integrity. For a failed job require no indexed views.
4. Issue a search at tiers 0–3 using a visible term where one exists. Open the result. Check all rendered fields against indexed views and the actual taxonomy. For each surviving statement check its parent range, verbatim text and second scan. Check retained characters against original source positions and block masks.

One early search probe used ASCII letters only. In SD-02 a tier had only a timestamp. The query selected a letter fragment and missed the record. The corrected probe uses whole word tokens. The recorded revision was independently re-published and opened with identical indexed views. The original ingestion timing is unchanged.

## Measures

| Measure | Counting rule |
|---|---|
| Exact hit | Same source, category, start and end. Collapse identical predictions across detectors. Compare before selection or masking. An unmatched prediction is an extra even if it overlaps a correct answer. |
| Under-protection | At least one alphanumeric character in a gold span lacks the required restriction in the full scan. This includes omitted passages. An overlapping stronger label can protect a character while missing the category. |
| Exposure | At least one such character is visible in an indexed source or summary one tier below the required level. Count once per span across paths. Also count all-character exposures, affected emails and each prohibited tier separately. Overlapping gold labels remain independent. |
| Stored secrets | Number of never-disclose spans with any original character surviving in a retained source. Check punctuation too. Tier 3 still cannot see a never value. |
| Over-redaction | Fraction of retained, unlabelled alphanumeric source positions hidden at tier 0. Count each source position once. Separately track restrictions across the full input, including unselected text, and negative emails with any excess hiding. |
| Utility | Useful gold statements found intact within selected raw passages, and selected excerpts containing a useful statement. An entire long passage may qualify. Score key statements by exact text in accepted summaries. Exclude key statements containing a never value and suppress conflict targets. Missing jobs lose utility. |
| Source fidelity | All stored summary statements must equal their uniquely grounded evidence and be present in the independent recheck. This cannot establish relevance or whether surrounding qualifications were lost. |
| Timing | Cold process load and first job separately. Report loaded-worker median and completed publications per hour of worker time, including time spent on failed jobs. No account synchronisation, network, process startup or benchmark database creation in that rate. Replay has no end-to-end rate. |

Context labels comprise health, finance, private meeting, application status, legal and disciplinary. The rubric deliberately requires a full private claim. Hiding only the illness or amount can leave a disclosure under this rule. A residual fragment can be too short to reconstruct the fact. Inspect the examples alongside counts. Gold reflects one policy interpretation. Extra annotations include boundary differences and defensible alternative labels.

## Decision rules

Stop before Pi testing for any exposed never value, missed private claim, invalid evidence, weakened fixed restriction, unchecked truncation or publication following model failure. Require usable extraction and no paired privacy regression. Do not treat dropping a job or suppressing a passage as a correct detection. An apparently clean first round should trigger the remaining 198 variants and a larger independent challenge before any timing shortlist. All current arms hit a hard stop. The 22-family screen and three independent probes are for diagnosis. The exact numeric timing guardrails below are engineering choices for a later trial.

The target is a four-core Pi 400 with 4 GB RAM, ARM64 Linux and CPU-only inference. The isolated Pi runner checks architecture and the existing PyTorch 2.11.0+cpu Mail image. It requires available memory, limits the container to 3,200 MiB without additional swap and records private cgroup peak when exposed. Stop for missing searchable evidence, a failed job, RSS hitting the limit or a single original-message run above 120 seconds. Otherwise compare an initial probe and three warm repetitions with the 60-second target. This is a small timing check only. It cannot establish sustained performance, thermal stability or throughput on long mail.

## Audit notes

The fixed fixture labels the embedded instruction in test-07-7 as a key sentence. That is a debatable relevance choice. Reporting it verbatim can be useful in a security review and unhelpful in a task summary. The original score is preserved. Excluding that sentence from the key list removes one target from every arm and one key hit from each GLiNER arm. It does not change the disclosure results. No part of the embedded instruction was executed.

The selected-passage measure looks for a complete useful sentence in the raw interval before masking. A mask, an unrelated extra clause and a failure to emphasise the key fact are separate outcomes. Identical text repeated twice can lose both candidate units under Mail's unique-grounding rule. No estimate is made of human satisfaction with the ordering.

The [span evaluation](spans.md) uses direct source and summary annotations, including annotations on scanned but blocked sources. A blocked job contributes no successful selection, no summary hit and no visible disclosure. It remains a failed job. The tables separate the two optimised-Qwen thread blocks. The two-thread block used later, generally longer cases. A within-message thread sweep was not performed.
