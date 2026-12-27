# SD-23 to SD-26 · where does evidence disappear?

[Protocol](freeze.md) · [Shared setup and metrics](../README.md) · [Decision](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-26-confirmation.md)

From the root of an SD-16-ready environment with verified Qwen, MiniLM and Presidio assets and the pinned Python 3.12 dependencies, use the following commands. GLiNER and GLiClass are not used.

```bash
cd services/mail/benchmarks/sensitivity-detection/campaign/next/focus
bash reproduce.sh "$work/new-focus" /absolute/path/to/archive/out
```

The optional second argument supplies the SD-19 historical rankings. Without it, the script regenerates them with Qwen and checks the expected totals. Rankings can vary across CPU backends. The fresh comparison always generates new rankings. Outputs must go to a new directory. The serial rerun avoids timing overlap. The original non-timed batches overlapped. Do not compare their elapsed times. All inference uses the SD-01 network guard.

For an evidence-only rescore on a writable copy, use `bash rescore.sh /absolute/path/to/archive/out`. No model weights are needed. This regenerates scores from archived predictions and the search response ledger. To rerun the actual 32-message collection queries with MiniLM installed, use `bash go find_notes.py /absolute/path/to/archive/out`. Search elapsed times will change.

## Inspect

- summary.csv lists gate failures. results.csv includes counters for eligibility, useful public alphanumerics, summary paths, index text and embedding bytes. Public body counts include unlabelled boilerplate. The separate useful metric is the union of alphanumeric positions inside authored useful literals, excluding gold. Useful public statements must be intact, with no rounding up for partial visibility.
- *.worker has one configuration line followed by one record per job. The unchanged Mail processor uses its qwen detector slot to call each trial. *.annotations.jsonl maps that slot to the experimental arm, preserves fixed origins and provides source and summary texts, gold and accepted ranges, published evidence and tier views. Offsets are Unicode code points, zero-based and end-exclusive. The combined arm includes SD-22 claim and identifier logic. Unused former value decisions appear under replaced for inspection only. Active decisions are under outputs.
- slots.jsonl, links.jsonl and blind.jsonl include synthetic MIME and oracle literals. The legacy deck comes from the parent generator's final split. The freeze contains hashes. A tilde in a fixture file generates a newline. No markup is passed to inference. Avoid quoting credential-format literals outside the evidence bundle.
- flow.csv tracks dedicated value proposals before fixed detection. role_ledger.csv identifies every value by original position. follow.csv is a secondary tier-0 diagnostic using the first sentence or conjunction split in the authored core. The original gold still governs every tier. *.ranges.csv gives below-tier leak counts per label. Native and exact-first typed source and summary results are available by category including component-only and union in each run's CSVs. See the parent README for definitions.
- live.csv and timing.csv give independent runs. Peak RSS is process high-water including Qwen and the frozen encoder, excluding parse child processes. CPU seconds use process_time across the job and four search/open calls, excluding subprocesses. Ingestion wall time excludes search. Tokens are Qwen tokens of concatenated cleaned sources before template overhead. Init includes configuration, classifier construction and model loading. One cold observation is omitted from warm summaries, without cache flushing.
- by_length.csv includes per-stratum counts. Index bytes sum UTF-8 rendered payloads and embeddings, excluding FTS overhead, table pages, retained segment storage and metadata. retrieval.csv and panel.csv use one positive member per blind family in a shared collection. Test queries target the public statement. They are authored by the same writer and contain no sensitive values. Only the opened view can earn usable credit. No inference occurs during replay except MiniLM indexing and query encoding.
