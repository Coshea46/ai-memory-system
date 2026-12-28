# SD-28 · Independent data harness

[Protocol and measurements](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-28-transfer.md) · [Mail model setup](../README.md)

## Handoff

Supply new train and development batches only. Keep final messages, final metadata and gold outside this workspace. Use one UTF-8 JSONL row per id in each file. The previous independent field conventions apply.

| File | Required fields |
| --- | --- |
| Raw | id, subject, from_name, from_email, body |
| Gold | id, annotations, public_statements |
| Group sidecar | id, split (train or dev), author_id, family_id, deck (natural or secret) |

Use stable unique message ids. The author identifies the independent writing session. A sender invented within a batch cannot identify that session. Give related variants, quoted threads, paired negatives and paraphrases the same family id. Use globally distinct family ids for unrelated messages. Keep those families and writers confined to one split across both decks. Report shared parent prompts, model versions and batch provenance. Independent chats using the same underlying LLM still share model biases.

An annotation has field, start, end, quote, category and tier. The quote must match the original decoded field at the zero-based Unicode range [start,end). The four valid fields are subject, from_name, from_email and body. Public statements use the same structure without category and tier. Keep overlaps, repeated text with explicit positions, uncertain, and empty arrays. Resolve numeric tiers using [Mail taxonomy](../../../../../src/mail/config/taxonomy.yaml). Use the string never for a never value. Keep uncertain as its own category and tier pending independent review. Optional ambiguities mirror the uncertain records with rationales. Optional no_body_sensitivity is true only when body contains no annotation of any kind. An independently double-annotated subset can be supplied separately for disagreement analysis. Do not adjudicate against predictions.

Each batch supplies raw, gold and groups paths plus SHA-256 digests, relative to a local manifest outside Git. The manifest is a JSON array. Each entry has split, raw, raw_sha256, gold, gold_sha256, groups and groups_sha256. Include train and dev. The coordinator can supply individual files, digests and batch metadata instead and the benchmark operator can generate the sidecars and manifest. Keep candidate and comparison archives outside Git.

## Commands

Run in the same Linux CPU environment as SD-27, using the pinned offline assets and absolute paths. The no-network wrapper does not download models. Use a new output directory per invocation.

```bash
bash go backend_check.py mini
bash go backend_check.py xsmall
bash go check_worker.py
bash go intake.py "$work/batches.json" "$work/ready"
```

Audit audit.jsonl, authors, family crossings, annotation support and duplicates.jsonl before fitting. The preflight rejects accidental final split declarations, exact normalized body duplicates across splits, repeated ids, mixed groups, original SD-27 release digests, unsupported tiers and misaligned offsets. It flags body word-trigram Jaccard at least .65 or containment at least .85 with ten shared trigrams. It case-folds, collapses spaces and normalizes digits for shingling. Exact duplicate checks preserve digits. Short templates or semantic paraphrases can evade lexical checks. This is a diagnostic, not proof of independence.

```bash
bash go screen28.py "$work/ready" "$work/natural-mini" --deck natural
bash go screen28.py "$work/ready" "$work/natural-mini-cross" --deck natural --context
bash go screen28.py "$work/ready" "$work/natural-deberta" --deck natural --backend xsmall
bash go screen28.py "$work/ready" "$work/secret-mini" --deck secret
bash go worker_dev.py "$work/ready" natural "$work/arms.json" "$work/worker"
```

The screen writes one directory per experiment. curves.jsonl contains raw per-category counts by field and threshold. ALL is a micro sum across category decisions. outside_task_chars can include other protected categories and is not a public utility score. selected.jsonl gives development calibration only. oracle.jsonl records boundary availability and, where supported, ordered probabilities on supplied spans. run.jsonl gives the class order, fit recipe, thresholds and saved parameter SHA-256. No positive support excludes that head from promotion. Empty category support disables a class rather than accepting arbitrary logits.

The worker JSON maps an arm name to a control or one or more checked NPZ files relative to the JSON. Each model includes file, sha256 and policy (global_cut or category). Review is optional for a dedicated never head and marks only proposed ranges falling between that lower threshold and the selected cutoff. Keep abstentions separate in trace outputs. Do not count a masked abstention as an exact detection.

```json
{
  "rules": {"control":"fixed"},
  "old": {"control":"mini+access"},
  "reference": {"control":"joined"},
  "candidate": {"models":{"claim":{"file":"natural-mini/gru/weights.npz","sha256":"REPLACE_WITH_RUN_DIGEST","policy":"global_cut"}}}
}
```

The wrapper runs a fresh temporary database per message. A same-message search miss is recorded separately if a valid reference permits an independent tier-specific open. A missing result reference stops verification. No raw mailbox or external account options. No final mode exists here. Any eventual final runner, family checks and scorer need a separate pre-input freeze.
