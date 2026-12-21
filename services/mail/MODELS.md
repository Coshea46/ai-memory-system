# Mail inference assets and offline check

Use Linux with a 64-bit userland and Python 3.12. The Dockerfile builds CPU-only llama.cpp locally for the target CPU architecture. The intended targets are x86-64 and ARM64. **Raspberry Pi compatibility, throughput and memory remain unverified.** Allow room for the native build, at least 1.3 GB of model files, the service and its working memory.

## First run without accounts

Run these commands from the repository root. The two setup commands require internet access. They verify the pinned SHA-256 digests before installing the assets. No provider registration, credential, service volume or GPU is required.

```sh
export MAIL_MODELS_DIR="$PWD/data/models"
mkdir -p "$MAIL_MODELS_DIR"
docker build --tag astra-mail:local services/mail
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$MAIL_MODELS_DIR:/models" astra-mail:local \
  python -m mail.processing.setup /models
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$MAIL_MODELS_DIR:/models" astra-mail:local \
  python -m mail.embedding /models
```

Compose mounts this host directory read-only at `/models` in Mail. Ensure UID 1000 can traverse the directory and read the files. Keep weights in the ignored `data/` tree or use a private host path set with `MAIL_MODELS_DIR`. When replacing assets stop Mail first, repeat the setup and restart. Model selection and checksums live in [assets.py](src/mail/processing/assets.py) and [embedding.py](src/mail/embedding.py).

| Purpose | Pinned artifact | Runtime |
|---|---|---|
| Passage selection, contextual sensitivity and summary | [Qwen2.5 1.5B Instruct Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9), revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, `qwen2.5-1.5b-instruct-q4_k_m.gguf` | [llama-cpp-python](https://llama-cpp-python.readthedocs.io/en/latest/api-reference/) 0.3.38, ChatML, two CPU threads by default |
| English entity recognition | [en_core_web_sm 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0), stored as `en_core_web_sm-3.8.0.whl` | Presidio Analyzer 2.2.366 and spaCy 3.8.21. The worker loads verified wheel data from a temporary directory. |
| Permitted search text and query embedding | [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, `minilm.onnx` and `tokenizer.json` | ONNX Runtime 1.32.0 and tokenizers 0.22.2 |

Run this same command on the Pi to measure peak worker memory and processing time. Network access is disabled for the container. Its only input is a synthetic workshop notice embedded in the smoke test.

```sh
docker run --rm --network none --read-only --tmpfs /tmp:size=192m,mode=1777 \
  -v "$MAIL_MODELS_DIR:/models:ro" astra-mail:local \
  python -m mail.processing.smoke /models
```

Check for `Presidio OK`, `Local Qwen OK` and timings. The program verifies an email-address detection, a source passage and a second, evidence-linked, separately classified summary. It exits unsuccessfully for missing, corrupt or incompatible assets or failed inference. In Compose the worker reports `setup_required` on setup failure. Fix the files or runtime and restart Mail. There is no model download during mail processing. Gateway receives no model assets or inference input.

A direct Python 3.12.3 run on an Intel Core i7-11850H, x86-64 Linux, with Python socket creation blocked and both real inference models, took 2.42 seconds to load and check and 16.14 seconds to process the notice. Peak process RSS was 2,200,044 KiB. These numbers exclude MiniLM, SQLite, HTTP handling and build memory.

## What is retained

Mail scans subject, sender, a UTC send timestamp, independent body variants and supported attachment text. It never asks the models to execute actions. A bounded parser subprocess receives MIME over a pipe. Body and attachment locators refer to cleaned representations. Offsets count Unicode code points and end just after the last character. The worker retains only annotated selections, attachment status and evidence-linked summary statements. Attachment filenames are discarded. Detected never-disclose text is replaced with one block character per code point before persistence, preserving the locations of independent overlapping annotations.

Qwen selects useful verbatim quotes and classifies sensitivity in separate passes. Presidio and local rules run on source text before slicing, including the context around a selected passage. The worker requires unique exact matches and omits uncertain passages. The single ordered summary is extractive. Qwen selects up to three complete statements from the full cleaned input. Each needs an exact match within one retained passage and passes through the detectors again. Missing input or conflicting body alternatives suppress the summary. Omitted or failed summary claims are tracked separately from source coverage. Statistical detectors can miss sensitive context or over-restrict ordinary text. Validate representative synthetic mail before granting access.

## Resource limits

Tune a new host with synthetic mail before connecting any inbox. Set `MAIL_CPU_THREADS` in the ignored Compose `.env` to an integer from 1 to 16 (default 2). This sets the Qwen generation and batch thread counts and the MiniLM intra-operation threads. Invalid values put the worker in `setup_required`. The runtimes can work concurrently. Compose also maps `MAIL_OMP_THREADS` (default 2) and `MAIL_BLAS_THREADS` (default 1) to OpenMP and OpenBLAS thread counts. Start with one thread each on a constrained CPU, then measure throughput, peak memory and dashboard responsiveness before increasing them. Recreate Mail after changing settings. For the standalone smoke command pass the same values via `docker run -e MAIL_CPU_THREADS=1 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1` before the image name.

- MIME up to 10 MiB, up to 64 parts and 16 attachments of at most 5 MiB each. The parser child has 384 MiB address space, 12 CPU seconds and 20 seconds wall time. A parser failure permits one body-only attempt.
- No external fetches, embedded document traversal, formula execution, OCR or macros. HTML extraction handles structural markup and common inline hiding, without a browser layout engine. PDFs use text geometry for simple left-to-right pages and a central two-column gutter. Unreadable pages are identified in attachment status. Complex layouts may be skipped or misordered.
- Office archives up to 512 entries and 16 MiB uncompressed. Up to 32 PDF pages, 32 events, 16 sheets, 256 rows per sheet and 128 columns. CSV and XLSX use the first populated row as headers. XLSX formulas are unsupported.
- At most 64 cleaned sources and 16,000 cleaned characters. Qwen accepts up to 6,000 input data tokens and 1,536 generated tokens per call within an 8,192-token context. Complete sources that cannot fit are skipped with partial coverage. A long response that overruns the generation limit can also cause a body-only retry or a failed job. An unprocessable message is never silently indexed as checked and empty.
