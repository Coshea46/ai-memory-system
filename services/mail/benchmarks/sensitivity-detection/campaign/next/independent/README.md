# SD-27 · Sealed Mail worker comparison

[Decision rules and configuration](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-27-freeze.md) · [SD-16 environment](../README.md)

Use the frozen commit on Linux with the local model directory and packages in manifest.json. All paths below are absolute. The offline wrapper fixes two CPU threads, blocks the network and uses temporary synthetic databases. Run from this directory with Python assertions enabled. Never put test material inside the checkout.

## Predict without annotations

Use UTF-8 JSONL with one unique string or integer id and body per line. Subject, from, to and date are optional string headers. Alternatively supply id and mime only, with the full synthetic message as a string. No label or family fields. Preserve original bytes, order and punctuation. The worker parses and cleans the message. Its source list is authoritative for offsets.

```bash
bash go seal.py
bash go predict_locked.py "$work/input.jsonl" "$work/out"
sha256sum "$work/out/PREDICTIONS.lock"
```

The first command must print the published manifest hash. The second takes raw inputs only. Send the final receipt hash to the coordinator before obtaining gold. Share only sources.jsonl with the independent annotator if canonical text is needed. Do not share any predictions with the annotator.

Each arm JSONL records one worker job per input with stages, scans, status, indexed views, opened results, evidence, detector spans and available decision traces. Tier keys with no result can be absent. The scorer reconciles each with Mail rendering. The revision is the storage record. Raw input and diagnostic annotations can contain synthetic secrets independently of storage. Keep values masked in prose. A missing summary has an explicit empty record. Only a normal, complete run produces the receipt.

An interrupted run can resume on the identical input, manifest and directory after a complete JSONL record. Do not hand-edit a partial record, bypass validation, restart a completed comparison for a better result or regenerate the seal. Report an interrupted write as an incident.

## Score only after locking predictions

Gold is a separate UTF-8 JSONL file with exactly one row per id. An optional family string groups related emails in bootstrap sampling. Use zero-based source indices from sources.jsonl, Unicode code points and exclusive ends. Supply verbatim text even on repeated matches. The taxonomy determines tiers. Nested labels are allowed. Use an empty spans array for a benign message. The optional useful array identifies complete intended public statements, using the same range format without category. Unavailable annotations cannot certify the utility gate.

```json
{"id":"format-example","family":"example","spans":[{"source":1,"start":0,"end":9,"text":"I am ill.","category":"health"}],"useful":[{"source":1,"start":10,"end":22,"text":"Bring chalk."}]}
```

```bash
bash go grade_locked.py "$work/out" "$receipt_from_coordinator" "$work/labels.jsonl" "$work/scores"
```

This checks the published receipt and every output digest before reading labels. The score directory must be new. It contains annotation JSONL per arm, summary and case CSVs, per-range policy exposure, native and exact-first metrics, paired contrasts and input provenance. Legacy literal-key metrics are unused. Use useful_public_t0 / useful_public for intact public utility. Column absence denotes zero counts for unobserved events. Missing denominators give no estimate.

For an internal rehearsal only, create a different empty work directory and use `bash go sample.py "$work"` to write three SD-16 calibration fixtures, one repeated-text check and oracle.jsonl. Use the commands above and substitute oracle.jsonl for labels.jsonl. Never combine these records with the independent evaluation. heads.py and the create option of seal.py are historical build steps, unnecessary for either phase.
