# SD-35 and SD-36 · Development audit and reference exchange

[Specification](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-35-specification.md) · [Development results](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-35-development.md) · [Coordinator protocol](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-36-protocol.md)

## Reproduce the C/H audit

Linux, Python 3.12, libseccomp.so.2, the repository Mail base/test installation and nervaluate 1.2.1. From this directory use a fresh absolute OUT and the original SD32-reproduction.zip as ZIP. SHA-256 `5edd0786c0bc0bdff709330ba8f17b8d37f9af679f22f68e89d44ceed2f17109`. The scripts reject other archives and verify the internal digest list. No model downloads. Use the original SD-32 commit for its historic whole-tree freeze check.

```bash
python -m pip install '../../../../../[test]' nervaluate==1.2.1
bash go audit35.py "$ZIP" "$OUT"
bash go replay35.py "$ZIP" "$OUT"
python -m pytest -q test_sd35.py
```

The candidate JSONL records each field under its original id and lists half-open offsets. The range ledger joins to the original archive by deck, id, source, start, end and category. Minimum extra counts all additional alphanumerics, regardless of their policy category. The value windows enumerate word and punctuation atoms independently of context. Repeated quotes cannot earn unique grounding. The harness only benchmarks subject/body proposals. Recomputed source metrics include all fields. Existing Blend utility, job, range and disclosure tables are extracted from SD-32. The worker replay compares scans, revisions, tier views and opens, leaving retrieval model quality out of scope.

## Validate independent participant files

Use the raw writer file and just the assigned response. Input schema and version are in the specification. Validation prints hashes only after full coverage, exact slice, taxonomy and structural checks. A failed validation gives no negative prediction. An explicit checked declaration cannot prove that the reader understood a field. The validator cannot judge semantic completeness.

```bash
bash go exchange35.py "$RAW" "$LEFT"
# Coordinator only, after all locks
bash go exchange35.py "$RAW" "$LEFT" "$RIGHT"
```

The optional second file adds left support, right support and one-to-one matched contextual items under mutual core containment with matching attribution and mode. This is a reference agreement diagnostic. It neither publishes records nor passes a candidate through Mail. Use the coordinator protocol for separate policy and utility checks.

## SD-36 · Locked reference scoring

[Results and interpretation](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-36-results.md). Run from the propositions directory in the SD-35 environment, with Python 3.12, NumPy 2.4.6 and nervaluate 1.2.1. The offline scorer checks the original release, all enclosed file digests, reconstructed batches, taxonomy, validator, receipts and permitted correction history. Use the absolute ZIP path to SD36-locked-scoring.zip and a fresh absolute OUT. No predictor, training, worker or network access.

```bash
bash go score36.py "$ZIP" "$OUT"
python -m pytest -q test_sd35.py test_sd36.py
```

- verified.json and format.csv preserve validation results. First refers to initial P batches, P to the delivered aggregate, corrected to the format revision and primary to the accepted decision on m050. The secondary sensitivity check uses corrected, with both unresolved batch 11 records still excluded. The primary scorer never edits an annotation file.
- support.csv and review.csv give per-id counts and uncertainty reasons. endpoints.csv lists numerical thresholds. Check format and minimum support separately. In every table R is the targeted deck. N1/N2 partition natural. Never add them to natural. Secondary rows repeat unaffected cases.
- exact.csv and native.csv give per-field, category and component counts. All excludes uncertain, which is a sidecar, and flattens unique typed parts within each field. A native row may be absent for an unexercised category. Undefined native rates may appear as zero. Use counts to identify untested labels. parts.csv and schemes.csv are compact extracts. The shared matcher preserves zero-based half-open offsets and converts ends to inclusive for native scoring.
- rates.csv uses paired family bootstrap intervals with 10,000 draws and seed 3601. Undefined ratios are omitted per draw. The numerator and denominator for F1 are twice matched count and summed support. Public positions include all characters inside public ranges. An intact statement requires inclusion in the other role’s public union. Order lr means left reference covered by right, rl the reverse. Never excess uses unique positions in the right annotation absent from the left.
- coverage.csv and ledger.csv compare all characters of each item with the other role's strongest typed restriction. Uncertain requires level 4 in this diagnostic. Only adequate_or_hold also credits uncertainty marks on the covering side. Links alone never protect. Links are covered by supporting positions attached to same-type overlapping items. The stricter proxy_links additionally requires matching attributes, mutual cores, and identical sets of links under one-to-one assignment. alignment.csv holds flat contextual matches. diagnostics.csv and breakdown.csv give post-lock checks, including only terminal punctuation missing versus other incomplete public ranges. These diagnostics do not change any gate.
