# Mail inference assets and offline check

Use 64-bit Linux and Python 3.12. Mail builds llama.cpp for the target CPU. The image includes the inference runtimes. Only the explicit setup commands fetch weights. Allow about 1.83 GB for the four files, additional space for the image and build, and enough RAM for all three models. Mail's 640 MiB temporary filesystem accommodates the roughly 478 MiB expanded spaCy wheel during startup.

## First run without accounts

From the repository root on a 64-bit Pi, use Bash and Docker Engine. For first setup, use a new directory so these checks cannot replace files in a running service. For a [Pi 400 rerun](#offline-pi-checks-and-measurements) with verified models, skip the download block. The build and two setup commands need network access. The tests use no registrations, secrets, mailbox or service volumes.

```bash
set -euo pipefail
test "$(uname -m)" = aarch64
export MAIL_MODELS_DIR="${MAIL_MODELS_DIR:-$PWD/data/mail-models-2}"
docker build --platform linux/arm64 -t astra-mail:local services/mail
docker run --rm --network none astra-mail:local python -c '
import platform, sys, torch
assert platform.machine() == "aarch64" and sys.version_info[:2] == (3, 12)
assert torch.__version__ == "2.11.0+cpu"
assert torch.version.cuda is None and torch.version.hip is None
print(platform.machine(), sys.version, torch.__version__)'
```

Only run the following block to install weights into a fresh model directory. Existing verified weights work unchanged.

```bash
mkdir -p "$MAIL_MODELS_DIR"
for setup in mail.processing.setup mail.embedding; do
  docker run --rm --user "$(id -u):$(id -g)" \
    -v "$MAIL_MODELS_DIR:/models" astra-mail:local python -m "$setup" /models
done
```

For x86-64 Linux, use the native Docker platform and omit the ARM import check. For a direct Python 3.12 installation, run `python -m pip install --find-links https://download.pytorch.org/whl/cpu/torch/ './services/mail[worker]'` inside a fresh virtual environment.

| Pinned artifact | Bytes | SHA-256 |
|---|---:|---|
| [Unsloth Qwen3.5-2B-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf) | 1,280,835,840 | `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223` |
| [Explosion en_core_web_trf-3.8.0-py3-none-any.whl](https://github.com/explosion/spacy-models/releases/tag/en_core_web_trf-3.8.0) | 457,421,864 | `272a31e9d8530d1e075351d30a462d7e80e31da23574f1b274e200f3fff35bf5` |

[Asset setup](src/mail/processing/assets.py) pins the GGUF to revision `f6d5376be1edb4d416d56da11e5397a961aca8ae`. Setup and worker startup check both sizes and hashes. The worker loads spaCy directly from the verified wheel in a temporary directory, checks its identity and active components, and runs a transformer forward pass before mapping Qwen. Missing files, a failed load or an incompatible template leave the worker in `setup_required`. Repair setup and restart Mail. There is no automatic model download or fallback.

- Presidio Analyzer 2.2.366 uses spaCy 3.8.21, Thinc 10.0.0, spacy-curated-transformers 0.3.1, curated-transformers 0.1.1, curated-tokenizers 0.0.10 and the [official PyTorch CPU wheels](https://download.pytorch.org/whl/cpu/torch/). Linux ARM64 uses `torch==2.11.0+cpu`. Linux x86-64 remains on `torch==2.10.0+cpu`. The existing rule recognisers still run.
- llama-cpp-python 0.3.38 loads the `qwen35` architecture, text only, without a vision projector. The GGUF's native chat template uses `enable_thinking=False` for passage selection and extractive summary generation. Both go straight to constrained JSON. It uses `enable_thinking=True` for source sensitivity tagging and the separate sensitivity scan of summary statements. Mail decodes only the final answer and resets the context after every call. Records and logs contain no reasoning.
- [MiniLM](src/mail/embedding.py) uses the same `minilm.onnx` and `tokenizer.json` from [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), ONNX Runtime 1.32.0 and tokenizers 0.22.2.

## Offline Pi checks and measurements

For a Pi 400 rerun, start in the repository root and run the [build and import block](#first-run-without-accounts) above. Set `MAIL_MODELS_DIR` to the directory containing your existing verified weights if it differs from the default. In the same shell, run both checks. Each starts a fresh network-isolated container. The first tests the live transformer, exact PERSON and email spans, and grounded Qwen output. The second keeps all three models loaded while processing a synthetic MIME message, publishing to temporary SQLite storage, creating permitted FTS5 and vector views, searching and opening the result.

```bash
offline=(docker run --rm -i --network none --read-only --cgroupns=private
  --tmpfs /tmp:size=640m,mode=1777 -v "$MAIL_MODELS_DIR:/models:ro"
  -e MAIL_CPU_THREADS=2 -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1
  astra-mail:local)
"${offline[@]}" python -m mail.processing.smoke /models
time "${offline[@]}" sh -ec '
  python - /models
  if test -r /sys/fs/cgroup/memory.peak; then
    printf "container_peak_bytes="
    cat /sys/fs/cgroup/memory.peak
  fi
' < services/mail/scripts/offline_publication.py
```

Both commands print elapsed seconds for MIME parsing, passage selection, Presidio (all calls combined), source sensitivity, summary generation and summary sensitivity. The full run also separates MiniLM and processor loading, embedding and publication, search, and open. These stage times are part of the aggregate timings. They exclude some orchestration and validation work. Only fixed labels and numeric measurements appear in the timing output.

Record `load_s`, `ingest_publish_s`, `search_open_s`, `elapsed_s` and `max_rss_KiB` from the second run. Elapsed time runs from model loading through open. The shell timer includes container startup and shutdown. Linux peak RSS measures the worker process alone. The private cgroup v2 peak, when available, also includes the parser, temporary filesystem and charged file cache. Repeat on the target Pi to check variability, available memory and whether processing fits the 30-minute job lease.

### Previous Pi 400 result with thinking on every pass

On this Pi 400, importing PyTorch 2.10.0+cpu exited with status 132. Replacing just the wheel with 2.11.0+cpu let the previous **all-thinking** smoke run complete. The owner measured 140.29 s to load, 583.02 s to ingest and publish, 0.06 s to search and open, and 2.44 GiB peak process RSS. The configuration with thinking limited to sensitivity tagging still needs a Pi rerun.

## ARM64 service handoff

After testing, use the [Mail setup guide](README.md#first-start) for an authorised installation. Set `MAIL_MODELS_DIR` in the ignored Compose `.env` to the absolute tested directory and ensure UID 1000 can traverse and read it. Compose mounts it read-only at `/models`. Validate with `docker compose -f compose.yaml -f compose.serve.yaml config -q`. For an approved upgrade, back up the existing volumes, then rebuild Mail from this checkout with `docker compose -f compose.yaml -f compose.serve.yaml up -d --build --no-deps mail`. Check the worker field in [Mail health](README.md#first-start) for `ready`. Starting an existing service can resume polling. The offline checks above never start Compose. New publications carry pipeline version `mail-2`. Existing records are not reprocessed automatically.

## What is retained

Mail scans subject, sender, a UTC send timestamp, independent body variants and supported attachment text. It never asks the models to execute actions. A bounded parser subprocess receives MIME over a pipe. Body and attachment locators refer to cleaned representations. Offsets count Unicode code points and end just after the last character. The worker retains only annotated selections, attachment status and evidence-linked summary statements. Attachment filenames are discarded. Detected never-disclose text is replaced with one block character per code point before persistence, preserving the locations of independent overlapping annotations.

Qwen selects useful verbatim quotes and classifies sensitivity in separate passes. Presidio and local rules run on source text before slicing, including the context around a selected passage. Selections and summaries may cite the subject, body or supported attachment text. Every quote must match exactly once in its claimed source. The worker rejects ambiguous or misattributed quotes without relocating them. Sensitivity tagging covers all sources, including sender and time. The single ordered summary is extractive. Qwen selects up to three complete statements from the full cleaned input. Each needs an exact match within one retained passage and passes through the detectors again. Missing input or conflicting body alternatives suppress the summary. Omitted or failed summary claims are tracked separately from source coverage. Statistical detectors can miss sensitive context or over-restrict ordinary text. Validate representative synthetic mail before granting access.

## Resource limits

Tune a new host with synthetic mail before connecting any inbox. Set `MAIL_CPU_THREADS` in the ignored Compose `.env` to an integer from 1 to 16 (default 2). This sets the Qwen generation and batch thread counts and the MiniLM intra-operation threads. Invalid values put the worker in `setup_required`. The runtimes can work concurrently. Compose also maps `MAIL_OMP_THREADS` (default 2) and `MAIL_BLAS_THREADS` (default 1) to OpenMP and OpenBLAS thread counts. Start with one thread each on a constrained CPU, then measure throughput, peak memory and dashboard responsiveness before increasing them. Recreate Mail after changing settings. For the standalone smoke command pass the same values via `docker run -e MAIL_CPU_THREADS=1 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1` before the image name.

- MIME up to 10 MiB, up to 64 parts and 16 attachments of at most 5 MiB each. The parser child has 384 MiB address space, 12 CPU seconds and 20 seconds wall time. A parser failure permits one body-only attempt.
- No external fetches, embedded document traversal, formula execution, OCR or macros. HTML extraction handles structural markup and common inline hiding, without a browser layout engine. PDFs use text geometry for simple left-to-right pages and a central two-column gutter. Unreadable pages are identified in attachment status. Complex layouts may be skipped or misordered.
- Office archives up to 512 entries and 16 MiB uncompressed. Up to 32 PDF pages, 32 events, 16 sheets, 256 rows per sheet and 128 columns. CSV and XLSX use the first populated row as headers. XLSX formulas are unsupported.
- At most 64 cleaned sources and 16,000 cleaned characters. Qwen accepts up to 6,000 input data tokens and 6,400 tokens for the rendered prompt. Each sensitivity scan allows 1 to 128 thinking tokens plus the closing marker and separator. All passes allow up to 1,536 final tokens including the stop token within an 8,192-token context. Invalid boundaries, incomplete responses and malformed final JSON fail the pass. A failed summary cannot supply evidence. Complete sources that cannot fit are skipped with partial coverage. A long response that overruns the generation limit can also cause a body-only retry or a failed job. An unprocessable message is never silently indexed as checked and empty.
