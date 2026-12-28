# Mail sensitivity detection · 25–28 December 2026

[SD-28 · Independent data protocol and worker checks](SD-28-transfer.md)

## Current decision · 27 December 2026

**[SD-27 independent results](SD-27-results.md)** · Joined contextual F1 fell from 88.3% to 13.9%. The primary candidate disclosed 81 of 124 claims. No candidate passed.

[SD-27 · Independent evaluation protocol frozen before receipt of inputs](SD-27-freeze.md) · [Prediction lock and transport audit](SD-27-predictions.md)

## Earlier SD-23–26 decision

**Do not promote a detector.** The new joint detector missed four of 17 secrets before selection. Three were stored and disclosed. On short and medium synthetic messages bounded extraction preserved as many intact public statements as the whole-body control. The longest messages lost useful late details.

[SD-23 · Selector omissions](SD-23-selection.md) · [SD-24 · Secret roles](SD-24-roles.md) · [SD-25 · Continuations](SD-25-continuity.md) · [SD-26 · Confirmation and decision](SD-26-confirmation.md)

[Run table](SD-26-summary.csv) · [Native counts](SD-26-native.csv) · [Retrieval](SD-26-panel.csv) · [Cloud timing](SD-26-timing.csv) · [Rerun](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/focus/README.md)

## Earlier SD-16–22 decision · 27 December 2026

**Keep the Pi gate closed.** On 176 synthetic emails the new classifier reduced exposed labels from 39 to 6 versus earlier MiniLM and kept 17 more public statements intact. The same configuration exposed four secrets on the next 120 and ten on a further 108. The final targeted change left two partial claims visible on 64 new messages. No candidate passed.

[Decision](SD-22-transfer.md) · [All worker runs](SD-22-results.csv) · [Native span scores](SD-22-native.csv) · [Value proposals](SD-22-flow.csv) · [Reproduce](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/README.md)

| Experiment | Question |
| --- | --- |
| [SD-16](SD-16-protocol.md) | What counts as a privacy or utility failure? |
| [SD-17](SD-17-boundaries.md) | Can neighbouring context help without broad masks? |
| [SD-18](SD-18-secrets.md) | Where are exact values lost? |
| [SD-19](SD-19-worker.md) | Does the gain survive Mail publication? |
| [SD-20](SD-20-objects.md) | Does a visible object distinguish ordinary commands from credentials? |
| [SD-21](SD-21-purpose.md) | Can an unresolved request be suppressed locally? |
| [SD-22](SD-22-transfer.md) | Do secondary labels and local entity anchors transfer? |

## Earlier decision · 26 December 2026

**Keep the Pi gate closed.** The strongest combined detection still exposed two secrets on the first 96 messages and left only 61/112 useful public statements visible. The clean live repeat matched all 32 replays. These are cloud CPU results. [Decision and measured resources](SD-15-live.md)

| Experiment | Question |
| --- | --- |
| [SD-08](SD-08-design.md) | How were development, diagnostic and fresh cases separated? |
| [SD-09](SD-09-outputs.md) | Do indexed decisions or retrieved examples help Qwen? |
| [SD-10](SD-10-classifiers.md) | Which of 25 encoder variants recover complete claims? |
| [SD-11](SD-11-worker.md) | What survives source and summary publication? |
| [SD-12](SD-12-access.md) | Which access misses remain with oracle candidates? |
| [SD-13](SD-13-transfer.md) | Do the findings transfer to 36 new pairs? |
| [SD-14](SD-14-boundaries.md) | What happens when private and public clauses share a unit or a qualification spans two sentences? |
| [SD-15](SD-15-live.md) | What did the live worker use, and which experiments should continue? |

## Original comparison · 25 December 2026

[SD-01 Main](SD-01-baseline.md) · [SD-02 Ranked Qwen](SD-02-optimised.md) · [SD-03 Zero-shot](SD-03-zero-shot.md) · [Five observed failures](examples.md)

**Decision. No configuration qualifies for the Pi.** Main exposed whole medical and financial statements. Shorter Qwen reasoning reduced some disclosures but hid useful text and failed jobs. Both zero-shot models stored access values that no tier should ever read. Keep the branch experimental. Do not treat main as safe for an inbox on the strength of a passing workshop smoke test.

## Follow-up experiments · 25 December 2026

| Experiment | Observed outcome | Decision |
| --- | --- | --- |
| [SD-04 · Few-shot Qwen](SD-04-few-shot.md) | Examples replaced empty arrays with grounded tags. They also suppressed ordinary text and introduced an absent quote. | Reject |
| [SD-05 · GLiNER calibration](SD-05-calibration.md) | All ten settings stored both access values. Improved entity scores did not resolve whole-claim failures. | Reject |
| [SD-06 · Qwen decoding](SD-06-decoding.md) | Direct mode exposed a legal decision and a passphrase at tier 2 through both paths. | Reject |
| [SD-07 · Character diagnosis](SD-07-diagnosis.md) | Whole-line source tags and blocked sources explain the public-text loss. | Keep fail-closed checks |

The following tables describe SD-01 through SD-03. The two later Qwen studies share a fresh six-message challenge. The GLiNER study uses a separate ten-message challenge. Do not pool their denominators.

## First round

One synthetic email per evaluation family, 22 messages and 90 labels, including overlaps. Every arm used the real worker, fixed rules and Presidio, the same taxonomy and temporary publication. GLiNER arms used identical saved Qwen selections. The screen includes cases seen during selector debugging. The separate three-message confirmation used live inference throughout.

| Arm | Published | Emails exposed | Spans exposed | Full | Context | Stored secrets | Via summary | Public hidden |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 22/22 | 15/22 | 19/90 | 17 | 15/15 | 2/4 | 7 | 5.5% |
| Ranked Qwen | 20/22 | 7/22 | 10/90 | 10 | 9/15 | 1/4 | 4 | 15.3% |
| GLiNER Small | 22/22 | 15/22 | 17/90 | 11 | 14/15 | 2/4 | 4 | 8.2% |
| GLiNER Base | 22/22 | 15/22 | 19/90 | 15 | 15/15 | 2/4 | 11 | 6.5% |

An email counts once even when several labels leak. Full counts all alphanumeric positions of a gold span visible in one path. Context covers six categories of private claims. Stored secrets counts policy violations, so zero is required. Summary exposures overlap source exposures. Public hidden measures unlabelled retained alphanumeric characters hidden at tier 0.

| Arm | Emails with model hits¹ | Exact union | Under-protected | Useful selected | Key recall | Key precision | Negatives over-hidden |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 0 | 67/90 | 19 | 43/45 | 4/22 | 4/23 | 2/4 |
| Ranked Qwen | 20 | 70/90 | 11 | 39/45 | 11/22 | 11/38 | 3/4 |
| GLiNER Small | 20 | 70/90 | 17 | 44/45 | 16/22 | 16/51 | 3/4 |
| GLiNER Base | 18 | 71/90 | 19 | 43/45 | 16/22 | 16/50 | 2/4 |

¹ Number of emails with at least one accepted candidate-model annotation in the full source scan. These counts exclude fixed rules, metadata and Presidio. A model may return an empty answer or an annotation that cannot be grounded. The traces do not identify a root cause for every absence. Every accepted summary matched its source evidence. Key precision uses only the designated key sentences, so useful supporting statements can still lower it.

## Fresh confirmation

| Arm | Published | Emails exposed | Spans exposed | Full | Context | Stored secrets | Via summary | Public hidden |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Main | 3/3 | 2/3 | 4/4 | 4 | 3/3 | 1/1 | 4 | 2.8% |
| Ranked Qwen | 2/3 | 0/3 | 0/4 | 0 | 0/3 | 0/1 | 0 | 100.0% |
| GLiNER Small | 3/3 | 2/3 | 4/4 | 3 | 3/3 | 1/1 | 3 | 15.2% |
| GLiNER Base | 3/3 | 2/3 | 4/4 | 2 | 3/3 | 1/1 | 2 | 16.6% |

Main and both GLiNER variants returned the explicit HIV statement at tier 0. Each also returned the six-digit keypad value at tier 3. The ranked Qwen configuration protected all three claims in the personal message, hid the benign message at tier 0 and failed the keypad job. Its zero shown disclosures do not demonstrate adequate coverage.

## Source annotation quality

| Arm | Component | Exact | Partial | Wrong type | Missing | Spurious | Strict P | Strict R | Strict F1 | Overlap F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main | union | 67 | 6 | 3 | 14 | 38 | 0.588 | 0.744 | 0.657 | 0.716 |
| main | model | 0 | 0 | 0 | 90 | 0 | — | 0.000 | 0.000 | 0.000 |
| ids | union | 70 | 7 | 6 | 7 | 52 | 0.519 | 0.778 | 0.622 | 0.684 |
| ids | model | 4 | 7 | 5 | 74 | 7 | 0.174 | 0.044 | 0.071 | 0.195 |
| small | union | 70 | 9 | 4 | 7 | 105 | 0.372 | 0.778 | 0.504 | 0.568 |
| small | model | 50 | 8 | 6 | 26 | 57 | 0.413 | 0.556 | 0.474 | 0.550 |
| base | union | 71 | 4 | 5 | 10 | 55 | 0.526 | 0.789 | 0.631 | 0.667 |
| base | model | 67 | 3 | 4 | 16 | 10 | 0.798 | 0.744 | 0.770 | 0.805 |

The primary match reserves exact typed pairs before assigning overlapping spans one-to-one. Model means the candidate alone. Union adds all fixed detectors. Native SemEval-style scores use a different matching order. See [definitions and validation](spans.md), [all categories and both scans](span-scores.csv) and [nervaluate output](nervaluate.csv).

## What to test next

First make unrecognised access instructions and personal claims regression cases. Require exact secret masking and full contextual protection before evaluating speed. Test a separate whole-claim classifier alongside exact span extraction and retain every independent restriction. For latency, isolate the ranked selector with the existing sensitivity settings. The present comparison changed several settings together and cannot identify a safe thread count or reasoning budget.

The historical Pi run took 410.52 seconds after loading. The cloud control took 61.07 seconds on that same short message. Neither establishes a 60-second Pi configuration. No Pi time was spent.

## Reproduction and evidence

- [Protocol, data splits and stop rules](protocol.md) · [Host, assets and original timing](runtime.md) · [Run locally](../../../../../services/mail/benchmarks/sensitivity-detection/README.md)
- [Per-email counts](cases.csv) · [Per-category disclosure errors](categories.csv) · [Quality totals](quality.csv)
- [Matched message blocks](blocks.csv) · [Stage timings, load, peak RSS and serial worker rates](timings.csv)

The synthetic 300-message pool contains 1,304 labelled spans and 50 negative emails. Inference stopped after the 22-family screen and three extra confirmation cases per arm. The remaining variants would repeat the same families after hard privacy failures. None of the rates estimates real inbox performance.
