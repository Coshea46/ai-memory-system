# SD-08 through SD-12

[Design](../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-08-design.md) · [Threshold choice](PLAN.md)

All jobs use synthetic input, Linux x86-64 and Python 3.12. Run the [parent setup](../README.md) through installation of the Mail, MiniLM and GLiNER assets. Keep the virtual environment active. Setup needs network access to public weights. Inference runs behind the SD-01 Linux seccomp guard. Allow several GB of disk space and several hours for serial CPU execution.

```bash
cd "$bench/campaign"
python -m pip install scikit-learn==1.8.0 scipy==1.18.1 sentencepiece==0.2.3 protobuf==7.37.1
export GLI_LIB="$work/gli"
python -m pip install --target "$GLI_LIB" --no-deps gliclass==0.1.22 transformers==5.5.4 huggingface_hub==1.12.1
python fetch.py "$MAIL_MODELS_DIR"
manifest=$PWD/models.sha256
(cd "$MAIL_MODELS_DIR" && sha256sum -c "$manifest")
bash reproduce.sh "$work/new-run"
```

GLiClass alone uses the isolated overlay. GLiNER uses gliner2 2.2.2 with Transformers 4.57.6. The default upstream tokenizer loads as pinned, including the Base tokenizer regex warning. No remote model code. Keep the checked-in SD-01 asset manifests. The four added [revision pins](fetch.py) and [SHA-256 hashes](models.sha256) include model cards, tokenizers and weights.

Use `bash rescore.sh /absolute/path/to/out` on an extracted evidence bundle. This needs the core Mail dependencies plus nervaluate 1.2.1 and libseccomp. Set MAIL_MODELS_DIR to an empty directory if no weights are installed. Rescoring reads only local traces and writes derived files beside them.

## Inspect a run

- The fixture generator reconstructs MIME and exact gold. Each split's gold JSONL gives ordered cleaned sources and annotations. Offsets are zero-based Unicode code points with an exclusive end. The prediction JSONL references that split and message ID. Use the fixed row plus each model row for pre-publication unions. A failed inference has no score. See raw GLiNER span controls for blocked source IDs.
- Model score streams begin with run metadata followed by unrounded matrices indexed by first row in `units.rows(split)`. Column order is `corpus.CATS`. The 25 frozen thresholds are checked against development refits. Qwen logs retain final answers only. Empty answers, absence of candidates and errors are distinct.
- Worker files have one header and one JSON object per attempted job. The generic processor calls every adapter through its Qwen sensitivity slot. Use the arm field and trace outputs for actual provenance. The annotations export relabels this slot and includes published text, evidence, all four tier views and explicit missing summary records. Each live job includes actual selector inference. Replay jobs use the digest-bound selection in ranks.jsonl or locks.rank. The ML detectors run on both source and summary even in replay.
- Native CSV files include strict, exact, partial and ent_type per category. `spans.native` converts the exclusive end to an inclusive endpoint. Strict requires both type and boundaries. Exact ignores type. Partial gives half credit for intersecting inexact boundaries regardless of type. Entity type requires a matching category with overlap. Native matching is order-sensitive on nested predictions. Typed CSVs use the separate one-to-one exact-first matching in SD-03. No summing per-type F1. The source summary tables repeat whole-source safety counters for each annotation subset.
- Worker policy scores are independent of span F1. Any original alphanumeric position exposed below its allowed tier counts as a leaked label, once across all publication paths. A single email can leak multiple overlapping labels. Public counts include all unlabelled alphanumeric positions. Body includes text attachments. Prose excludes attachments. A statement must have all alphanumeric positions visible in excerpts to count as useful. Public availability includes omissions and failed jobs. Negative-body omission requires the whole body to be absent. A failed scan cannot establish safety. Paired intervals resample whole families with replacement, dropping draws with no denominator.
- All values in these traces are entirely synthetic. Keep credential-shaped literals masked when quoting examples outside the benchmark.
