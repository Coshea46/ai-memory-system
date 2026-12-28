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
