# SD-27 · Does the contextual gain transfer to an independent writer?

27 December 2026 · [Frozen manifest](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/independent/manifest.json) · [Commands and formats](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/independent/README.md) · [Prior decision](SD-26-confirmation.md)

**Prospective protocol only.** No independent messages or labels were available to the predictor at freeze. The coordinator is arranging a separate synthetic writer who did not receive the benchmark purpose. No authorship-thread access. External authorship tests transfer across styles. It cannot establish real-inbox performance.

## Hypothesis and estimands

SD-22 anchors will reduce the fraction of gold spans disclosed below tier relative to the earlier MiniLM + access control. The planned utility contrast is the fraction of intended public statements available intact at tier 0. Report both and the absolute gates, including failures even if the relative contrast is favourable. Keep every supplied email in input order. No data-dependent arm or sample selection. The total, family counts, category balance and annotation coverage are unknown at freeze.

| Arm | Frozen change | Passage and summary |
| --- | --- | --- |
| fixed | Mail rules and Presidio alone | Bounded |
| mini+access | Original MiniLM linear heads at .35 and access rules | Bounded |
| joined | Joined contextual cues, global .60 and access rules | Bounded |
| category | Joined contextual cues with category cuts and access rules | Bounded |
| conservative | SD-19 public veto, .34 floor, .17 permanent abstention and scoped secrets | Bounded |
| **anchors** | **Primary** SD-22 secondary labels, .25 personal cut, local entity anchors and SD-21 envelope | Bounded |
| joint | SD-26 selective continuity and role model at .50 | Bounded |
| main | Checked-in Qwen3.5-2B Q4_K_M for all four tasks | Qwen |

Category cuts are .50 health, .55 finance, .50 legal, .60 disciplinary, .15 application status and .50 private meeting. Remaining parameters, prompts, grammars, policy, source code and dependency versions are locked by the manifest. The two-thread Qwen baseline uses 8,192 context tokens, seed 0 and the original 128-token reasoning budget. SD-23 bounded extraction chooses at most eight units and 1,200 quote characters, with the first three proposed as summary. All variants retain Qwen's fit test, fixed detectors, worker validation, source and summary scans, storage masking, evidence propagation and retrieval at tiers 0–3. The main contrast mixes selection and detection. Compare source scores to isolate detection. Compare the seven bounded arms for matched publication.

## Order of operations

1. Publish manifest SHA-256 `14aa0a13ace44eccc525de929af1db0c40a765658eb1d30832289ee20ee4a052` in the draft PR before receiving raw input. Archive the actual fitted coefficients as JSON. No training, recalibration or model choice during this comparison.
2. Accept only synthetic inputs from the coordinator. Hash raw bytes, parse canonical sources and run all eight workers. Save per-message final structured answers where returned, accepted predictions, decision traces, revision, evidence, index and open results. No reasoning traces. Preserve negative and failed records. Reconcile every published segment and tier. Stop on an integrity error and record it.
3. Publish the SHA-256 of PREDICTIONS.lock before requesting or accepting any annotations. It binds the input and manifest hashes to all output files. The independent annotator must remain blind to detector outputs. Source text alone can be supplied for offset alignment.
4. Check that external receipt before reading gold. Require complete id coverage, exact source index, verbatim Unicode half-open offsets and valid categories. No guessed ranges, model judges, retuning or test-driven exclusions. Hash the gold. Report independent results separately. Any label ambiguity or broken input remains an explicit limitation.

## Measures and gate

- Count a disclosure once per label if any protected alphanumeric position appears below its required tier via passage or summary. Count unmasked storage separately for never, including punctuation. Record per-tier exposed positions, overlap at maximum tier, omissions, hidden public text, blocked sources, abstentions, missing responses and job failures. Omission gives no source recall credit.
- An authored public statement counts only if no gold range intersects it and all its alphanumeric positions are visible in the original non-summary passage at tier 0. Include unavailable statements and all unlabelled body and attachment alphanumerics in their respective denominators. Headers and summaries cannot rescue a lost body.
- Use the [existing scoring definitions](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/README.md) for native nervaluate 1.2.1 strict, exact, partial and ent_type and the separate exact-first one-to-one diagnostic. Report source and evaluated summary statements separately, accepted arm alone and union with fixed detectors. The fixed arm has no added model. Summary targets inherit the exact intersecting source ranges. A missing summary has no invented target. Native overlap assignment can be order-sensitive.
- Compare anchors minus each reference with 10,000 paired family bootstrap draws, seed 2701, percentile 95% intervals. Omit draws with zero denominator. Use id when no family is supplied and flag the dependence risk. Secondary contrasts are descriptive. Do not infer zero risk from zero observed errors.
- Keep [SD-16 absolute thresholds](SD-16-protocol.md). Require zero leaks, zero never storage, no failed jobs, missing responses, unscanned sources, invalid evidence or wholly unavailable benign bodies, at least 95% public statements intact, 90% body availability and 90% exact contextual recall. Also veto any source under-protection even when selection conceals it. No passing decision without never, context and public utility coverage. Report untested categories. No Pi run or deployment decision follows automatically.
