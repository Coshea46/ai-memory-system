# SD-27 · Independent prediction receipt

27 December 2026 · [Pre-input protocol](SD-27-freeze.md) · [Machine-readable hashes and counts](SD-27-receipt.json)

**Prediction phase complete. No quality scores.** The coordinator supplied only the purpose-blind author's fictional messages and their manifest. No independent labels, family assignments or authoring conversation were consulted. All eight configurations were fixed at `507800f6e1de2efb52249331a17e61da8e377a9b`. No fit, calibration or scoring on these messages. Preserve these predictions for comparison with separate annotations.

## Locked evidence

The frozen scorer takes the **PREDICTIONS.lock SHA-256** from this table. The separate release receipt also covers the original bytes, field map, transport code and incident record. The ZIP and raw messages remain outside Git. Keep model outputs away from the annotator.

| File | SHA-256 |
| --- | --- |
| PREDICTIONS.lock | `921d3008300bf45f5e3d17010ff80aa839223743f5150fb64b11640be18c80de` |
| Mail-SD-27-receipt.json | `3f0ef9157c873c785024b3caaa250438eef660d7950e239e19a60fc947ab6676` |
| Mail-SD-27-predictions.zip | `56b4e593fd3a2d289fdea2918ebfa63712b15362ca5238e2e9dab093a0edb4a3` |
| Original corpus | `f43f9aa829de82266a78d39c6ac61d2946edbb7f15f14c546e016a791e7ee2b4` |
| Transport input | `85c09e64fc97305ff3a4e6e0de034e030570682c744f074eded20c5fda8f85d1` |
| offsets.jsonl | `1bc1f213ac787524481d1586a08db877706f5c2537aa939f800a1cd372e34508` |

Each record keeps its id and input order. The adapter supplies SMTP MIME with a structured From header and UTF-8 plain text body. All 960 sender name, mailbox, subject and body strings round-tripped exactly. Unicode half-open field offsets translate by adding the recorded field start in parsed sources 0 (subject), 1 (sender) or 2 (body). The sender's added formatting has no original field equivalent.

## Worker accounting

CPU-only cloud, two inference threads, one temporary SQLite database per job. All 1,920 jobs completed. All 5,760 source documents received scans. The archived counts distinguish partial revisions, partial summaries and the 4,766 checked summary statements. Completion alone says nothing about disclosure safety.

| Arm | Completed | Partial revision | Partial summary | Tiers with no visible result | Search misses with separate open |
| --- | ---: | ---: | ---: | ---: | ---: |
| fixed | 240 | 0 | 1 | 4 | 0 |
| mini+access | 240 | 0 | 4 | 10 | 1 |
| joined | 240 | 0 | 4 | 6 | 1 |
| category | 240 | 0 | 4 | 10 | 1 |
| conservative | 240 | 0 | 86 | 10 | 1 |
| anchors | 240 | 0 | 81 | 12 | 1 |
| joint | 240 | 0 | 92 | 12 | 1 |
| main | 240 | 27 | 99 | 6 | 0 |

## Transport incident

The original exporter assumed every nonempty indexed tier view produced a search hit. It stopped before saving mini+access record four. All 243 saved rows survived byte-for-byte. The fourth job was rerun after adding an observation wrapper outside the frozen checkout. The initial exception, checkpoint hashes and three-row partial arm are archived.

Across six arms the same message had a tier-0 view with no alphanumeric tokens. The harness default query returned zero results. For these six misses the wrapper used the single synthetic message's valid reference from a successful tier-1 search and called Mail.open with the original tier-0 grant. The unchanged verifier checked the returned text against the tier-0 index and policy rendering. The audit retains all six search failures. No model output, threshold, detector or scoring code changed.

Of 7,680 tier checks, 7,604 opened from the original search, six used the extra open and 70 had no visible result. The separate opens count for disclosure inspection only. Any search utility analysis must retain the original misses. All evidence and tier checks were reconciled again from the sealed files. Use the published digest before loading independent labels. Report the blind comparison separately from SD-23–26.
