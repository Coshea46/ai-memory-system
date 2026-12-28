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

## SD-29 to SD-32 · Reproduction

[Data and splits](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-29-supervision.md) · [Experiments](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-30-heads.md) · [Roles and grounding](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-31-secrets.md)

Use a new absolute workspace W with the five released input folders under $W/input matching released.json. Keep the independently withheld data elsewhere. The supplied evidence archive also contains completed outputs. For a new run create empty destinations and copy the JSON configuration files. The development transfer control references the byte-identical trim model under runs/unit. Copy the validated trim folder to this path when rebuilding. Never include the invalid preliminary punctuation comparison.

```bash
mkdir -p "$W/runs" "$W/tables"
bash go similar29.py "$W/input" "$W/extended.jsonl"
bash go release29.py "$W/input" "$W/prep" "$W/extended.jsonl"
for d in natural secret
do
  for e in mini xsmall
  do
    bash go screen28.py "$W/prep" "$W/runs/$d-$e" --deck "$d" --backend "$e"
  done
  bash go screen28.py "$W/prep" "$W/runs/$d-mini-context" --deck "$d" --backend mini --context
done
for e in middle mini
do
  bash go expand29.py "$W/prep" "$W/runs/pool-$e" "$e"
  bash go lattice30.py "$W/prep" "$W/runs/edge-$e" "$e"
done
bash go unit30.py "$W/prep" "$W/runs/validated"
mkdir -p "$W/runs/unit"
cp -r "$W/runs/validated/pool-trim-10-balanced" "$W/runs/unit/"
bash go blend32.py "$W/prep" "$W/blend"
bash go inspect30.py "$W/prep" "$W/runs/edge-middle/secret-shapeaug-9-transition" "$W/role-probe.jsonl"
bash go role_screen31.py "$W/role-probe.jsonl" "$W/ablate2.jsonl"
bash go summarize32.py screens "$W" "$W/tables"
```

For exact worker replay prefer the archived weights and supplied control, pilot, scoped, blend and narrow JSON files. Training across library versions or hardware can drift. The loader checks each digest. final32.py creates blend and narrow configurations from the screen when reproducing training from scratch. Run sequentially to limit RAM.

```bash
for d in natural secret
do
  for k in controls pilot scoped blend narrow
  do
    bash go worker_dev.py "$W/prep" "$d" "$W/$k.json" "$W/$k-$d"
  done
  bash go score_dev32.py "$W" "$d"
done
bash go summarize32.py workers "$W" "$W/tables"
bash go audit32.py "$W"
```

Use blind32.py verify against the frozen archive and the exact PR commit. Predict accepts only id, subject, from_name, from_email and body. Score runs later with the independently recorded prediction lock hash. Never substitute a new weight or change a threshold on blind inputs.

```bash
bash go blind32.py verify "$W"
bash go blind32.py predict "$W" "$raw" "$raw_sha" "$out"
# Only after publishing the digest of PREDICTIONS.lock and receiving gold
bash go blind32.py score "$W" "$out" "$receipt_sha" "$raw" "$gold" "$gold_sha" "$deck" "$dest"
```

## SD-33 · Verifying the blinded prediction archive

The [receipt and coverage report](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-33-predictions.md) records the three SHA-256 locks and the full archive digest. Extract the separate blind predictions ZIP to B. Use the pinned SD-32 environment and freeze. Verify the archive's internal checksums, then regenerate only the mechanical validation tables in a fresh directory outside the repository.

```bash
(cd "$B" && sha256sum -c SHA256SUMS)
bash go "$(realpath --relative-to="$PWD" "$B/check_predictions.py")" "$B" "$B/rechecked"
cmp "$B/evidence/confirmation.json" "$B/rechecked/confirmation.json"
```

The archived split audit reads only raw inputs and the training assignment registry. The prediction checker verifies receipt hashes before reading worker output. Neither requires labels. Keep D, E and G separate with their original input and lock when running the subsequent post-lock scorer.

## SD-34 · Independent scoring replay

See the [decision and paired estimates](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-34-results.md) and [diagnostics](../../../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-34-diagnostics.md). Use the SD-32 environment and verified W assets. Extract the SD-34 archive into A, then the enclosed SD-33 blind archive into a separate B. Use absolute paths. In this directory run the following with a fresh R outside the repository.

```bash
export W A B R
export DOC=$(realpath ../../../../../../../docs/services/mail/benchmarks/sensitivity-detection)
(cd "$A" && sha256sum -c SHA256SUMS)
(cd "$B" && sha256sum -c SHA256SUMS)
bash "$A/replay.sh"
```

The script verifies the SD-32 freeze and scores each original writer separately using the committed prediction locks. aggregate34.py checks release digests, group assignments and QA draws, then rescores the exact records for DE, QA1 and QA2. analysis34.py exports diagnostics and cross-checks exact counts by set intersection. The script compares all resulting score directories byte for byte, excluding redundant input copies. Neither script runs prediction. Preserve the archived scripts alongside the released gold and the corresponding worker records.
