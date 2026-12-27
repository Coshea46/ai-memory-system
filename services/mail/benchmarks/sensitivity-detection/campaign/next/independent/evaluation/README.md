# SD-27 · Rescore the independent release

[Protocol](../../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-27-freeze.md) · [Receipt](../../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-27-predictions.md) · [Results](../../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-27-results.md)

Use the original benchmark environment (Python 3.12 and dependencies from the frozen manifest, Linux with libseccomp). No inference step or model downloads are needed. From this directory, unpack the unchanged prediction ZIP and place the two original independent gold files in a second directory. Use a new output path.

```bash
bash rescore.sh "$work/prediction-release" "$work/gold" "$work/new-run"
cd "$work/new-run"
sha256sum -c SHA256SUMS
sha256sum SHA256SUMS
```

The last digest should be `7fb1a60ee1ce539a4034d67e1ffd4b23de59c94ff938fbb0013431fcf0a9f9ab`. The script checks the hard-coded pre-release prediction receipt, every listed file and the original gold SHA-256. The initial archive SHA-256 can be checked before extraction using the published receipt. Never recreate the model freeze for scoring.

## Files

- mapped.jsonl retains decoded offsets and canonical Unicode half-open spans. The raw gold includes 17 annotations marked uncertain. The ambiguity list mirrors these and adds rationales. Named labels enter the unchanged grade_locked.py. Uncertain annotations remain separate. No model is credited with guessing a category for them.
- frozen/ reproduces the original tables and per-arm annotations. Its summary uses the 842 named annotations. The legacy negative indicator counts completely unlabelled messages, of which there are none. The useful/key counters for older fixtures are unused. Read useful_public and useful_public_t0 instead. The original body denominator includes uncertain-only text.
- details/gold-vs-predictions.jsonl contains all arms and stages with explicit empty results, uncertain ranges, accepted detections, evidence and published views. The archived raw run supplies the full revisions and task traces. non-exact.jsonl lists exact-first errors by component with tuples [start,end,category]. Match on id, arm, stage and index. Respect the sample_id field in the annotation export.
- native.csv and exact-first.csv retain the original aggregate and per-category metrics plus parallel context-only results. Scope all uses 19 categories, context filters both lists to six before matching. Component arm uses only accepted annotations attributed to the candidate. Fixed has no added model. Union includes metadata, rules and Presidio. Identical range/category triples count once. Each summary target is an evidence intersection and a separate check, not another source case. source-scores.csv aligns the two schemes, including unexercised categories. Never interpret library zeros for absent categories as measured recall. First-prefixed fields use exact-first one-to-one matching.
- disclosure.csv and ranges.csv give actual denied-tier exposure, counting once per label even when both paths disclose. ALL excludes uncertain. A wrong tier with full coverage is distinguished from absent positions. Uncertain is reviewed against withholding at every tier without inventing a never label. Exposure and coverage require alphanumeric positions. Recoverable storage is measured separately. Source-detections counts annotations before deduplication. It does not count actual secrets.
- utility.csv uses the body excluding both known and uncertain ranges. Hidden means retained but unavailable at tier 0. Omitted means no retained source range. Intact requires every alphanumeric position in an authored, non-overlapping statement to be visible at tier 0 in source passages. Verbatim_intact additionally requires punctuation and whitespace positions. A mixed statement with disclosed protected text earns no public-only credit.
- intervals.csv uses 10,000 draws of 240 message ids with replacement, seed 2701, to estimate exact-first F1 uncertainty. Frozen paired.csv covers the preselected contrasts. subsets.csv includes a diagnostic dropping entire messages with uncertain annotations. joined-boundaries.csv checks the original .60 decision against recorded pre-classification candidates. No parameter was refit.
