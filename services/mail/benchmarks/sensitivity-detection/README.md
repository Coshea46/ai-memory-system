# Mail sensitivity detection

[Protocol and reports](../../../../docs/services/mail/benchmarks/sensitivity-detection/README.md)

Use Python 3.12 on x86-64 Linux with GCC, G++, make and libseccomp2. The optional benchmark dependencies stay outside the service. The scripts create synthetic messages in memory and use a temporary database for each job. They accept no mailbox or account settings.

## Setup

Start at the repository root. Use an empty directory for new weights. Setup requires network access. Allow several GB for weights, wheels, temporary files and the compiler.

```bash
set -euo pipefail
bench=services/mail/benchmarks/sensitivity-detection
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
source "$work/venv/bin/activate"
export MAIL_MODELS_DIR="$work/models"
export CC=gcc CXX=g++ CMAKE_BUILD_PARALLEL_LEVEL=5
export CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_CUDA=OFF -DGGML_OPENMP=ON -DLLAMA_CURL=OFF"
python -m pip install --find-links https://download.pytorch.org/whl/cpu/torch/ \
  -c "$bench/shared/cloud.lock" './services/mail[worker,test]' \
  'nervaluate==1.2.1' 'gliner2[local]==2.2.2' 'transformers==4.57.6' sentencepiece protobuf
python -m pip check
python -m mail.processing.setup "$MAIL_MODELS_DIR"
python -m mail.embedding "$MAIL_MODELS_DIR"
python "$bench/shared/assets.py" "$MAIL_MODELS_DIR"
```

The worker verifies Qwen, spaCy and MiniLM on load. The GLiNER installer checks the revision and SHA-256 manifest before use. Run inference in a separate step. The Linux wrapper denies networking before native imports, checks the filter works, disables ONNX telemetry and sets Hugging Face offline mode. It aborts if seccomp is unavailable.

## Reproduce the comparison

```bash
bash "$bench/reproduce.sh" "$work"
```

The command prints a new results directory and runs serially to cap memory use. Budget at least an hour for the full CPU comparison, depending on the host. Keep the per-run JSONL files to regenerate the CSV tables. The first line holds configuration and loading times. Subsequent lines hold synthetic traces. No reasoning tokens are saved.

Run a smaller test independently, in the same activated environment.

```bash
bash "$bench/baseline/run.sh" --split dev --limit 1 > "$work/control.jsonl"
bash "$bench/optimised/run.sh" --split dev --limit 1 > "$work/ids.jsonl"
bash "$bench/zero-shot/run.sh" small --split dev --limit 1 > "$work/small.jsonl"
python "$bench/shared/score.py" "$work/small.jsonl"
```

Use `--start` and `--limit` to cover a contiguous slice. There are 80 development and 220 test rows. The separate `confirm` split has three messages. For an ablation, change one of `MAIL_CPU_THREADS`, `--ctx` or `--think` on the optimised command. The zero-shot runner accepts `small` or `base`, a probability threshold and a JSON file of descriptions via `--schema`. Preserve every taxonomy key. Boot a separate process for each variant. The shortened context and encoder cap reject oversized inputs.

The paired GLiNER runs reuse actual Qwen IDs from `rank.py`, keyed by a digest of all parsed sources. Only the selector is replayed. The separate confirmation calls run every model live. To repeat the rejected selector pilot, use `bash "$bench/zero-shot/run.sh" small --pilot --split test --limit 22`. Never count failed jobs as successful redactions.

Use `python "$bench/shared/aggregate.py" RESULTS NEW_TABLE_DIR` to score the full set of saved traces. A missing search hit is a validation failure. To repeat only the retrieval check on a historical trace, run the command below with a different output path. It re-publishes the same synthetic revision, asserts identical views and preserves original timings.

```bash
PYTHONPATH="services/mail/src:services/mail/scripts:$bench/shared" \
python "$bench/shared/offline.py" "$bench/shared/recheck.py" "$MAIL_MODELS_DIR" \
  "$work/ids.jsonl" > "$work/ids-rechecked.jsonl"
```

## Pi 400

The shortlist is empty. `bash services/mail/benchmarks/sensitivity-detection/pi.sh` exits with status 3 before accessing Docker. No candidate currently qualifies for target timing. A later passing Qwen configuration can be recorded in the shortlist with its thread count, context and thinking budget. The runner requires the existing verified ARM64 Mail image and weights. It mounts the benchmark, source, entry script and models read-only, disables networking, caps memory and runs one initial plus three loaded repetitions. No Compose, grants, inbox volume, service start, code build or installation is involved. It refuses an incompatible checkout. An encoder would require a separately qualified ARM64 image.


## Inspect predictions

Run `PYTHONPATH=services/mail/src python "$bench/shared/spans.py" RESULTS SPAN_OUTPUT` on the saved traces. This regenerates `annotations.jsonl`, `span-scores.csv` and `nervaluate.csv`. The script runs offset and one-to-one matching controls before export. See [the span protocol](../../../../docs/services/mail/benchmarks/sensitivity-detection/spans.md) for the distinction between model-only scores, the full detector union and disclosure.

The first eight ranked-Qwen screen messages used four CPU threads, the remaining fourteen used two. These are different message blocks. The comparison cannot isolate a thread-count effect. The confirmation set uses four for ranked Qwen. Both encoder arms use two.

`blocks.csv` separates the two matched message blocks. A blank count in this file means zero observed events. Timing fields without a measurement stay blank. `timings.csv` includes loading and first-job times, a median over all successful loaded jobs, and the median after the first job where available. No throughput is computed for selector replay.

## Follow-up studies

From the prepared environment above, run `bash "$bench/follow-up.sh" "$work"` to create three new output directories. Dependencies, weights, offline guard and CPU settings are unchanged. Allow several hours on a slow CPU. The command runs serially. Each study can also run separately with the commands inside the script. The shared evaluator verifies the expected sample order, checks visible text against Mail search and open, and writes annotations, counts, one-to-one scores and native nervaluate tables.

| ID | Folder | Controlled change |
| --- | --- | --- |
| SD-04 | [few-shot](few-shot/) | Append 17 hand-authored demonstrations to the sensitivity prompt. Capture only synthetic final answers before validation. |
| SD-05 | [calibration](calibration/) | Compare original and expanded description dictionaries for each encoder, sweep returned development confidence scores, then evaluate frozen thresholds through native decoding. |
| SD-06 | [decoding](decoding/) | Isolate Qwen configuration changes, screen on development sources and re-run the selected alternative on the SD-04 challenge. |

The two Qwen studies share six confirmation messages and their control traces. The decoding search uses separate development messages, with no access to confirmation answers during selection. SD-05 uses a different challenge. The benchmark commands accept only built-in synthetic cases. The offline inference code has no production entry point. Machine-readable evidence contains literal synthetic access values for offset checks. Do not adapt the raw-answer tracer to private inputs.

Before running the studies, test the harness from the repository root.

```bash
PYTHONPATH="services/mail/src:services/mail/scripts:$bench/shared" \
  python -m pytest -q services/mail/tests "$bench/shared"
```

To regenerate only the tables from saved traces, use the following commands. Set `out` to the directory containing the three extracted folders. Keep the local weights directory variable set for the offline wrappers. Report mode requires no inference.

```bash
PYTHONPATH="services/mail/src:services/mail/scripts:$bench/shared:$bench/few-shot" \
  python "$bench/few-shot/report.py" "$out/sd04"
bash "$bench/calibration/run.sh" "$out/sd05" report
bash "$bench/decoding/run.sh" "$out/sd06" report
```
