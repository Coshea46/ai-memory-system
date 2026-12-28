# SD · Runtime and target

[Decision](README.md) · [Stage measurements](timings.csv) · [Pinned environment](../../../../../services/mail/benchmarks/sensitivity-detection/shared/cloud.lock)

## Cloud host

Debian 13, x86-64, AMD EPYC 9V74, nine logical CPUs visible to the process, 10,206,448 KiB physical memory reported by the guest, no swap. CPU only. Python 3.12.16. The processor model string includes the physical product's core count. The guest had nine available CPUs.

The runtime used the repository's CPU-only build flags for llama-cpp-python 0.3.38 with native tuning disabled. It reported AVX2, FMA and OpenMP. All runs used two OpenMP threads, one OpenBLAS thread and disabled tokenizer parallelism. The four-thread SD-02 block also changes MiniLM intra-operation threads. The service dependencies passed pip check. The benchmark process adds the experimental extraction packages without changing Mail.

The first online-capable startup was stopped by automatic review on a native telemetry connection. All reported model runs used a Linux syscall filter before model imports, disabled ONNX telemetry and kept the smoke command's Python socket guard. An early overlapping third full worker was killed during loading and produced no measurements. Complete runs used fewer concurrent workers. Cloud runs overlapped, so timings describe observed execution under contention. Repeat serially for a controlled performance comparison. No account, user MIME, external inference or production database was involved.

## Assets and ARM64

| Asset | Licence and compatibility check |
|---|---|
| [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) / [Unsloth GGUF](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/f6d5376be1edb4d416d56da11e5397a961aca8ae) | Apache-2.0. Q4_K_M, 1,280,835,840 bytes. Mail verified the digest, qwen35 architecture and native thinking boundaries. |
| [en_core_web_trf 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_trf-3.8.0) | MIT wheel metadata, 457,421,864 bytes. Loaded with Presidio Analyzer 2.2.366 and spaCy 3.8.21. Fixed across arms. |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) | Apache-2.0. Pinned ONNX and tokenizer digests, CPUExecutionProvider. |
| [GLiNER2.5](SD-03-zero-shot.md) | Apache-2.0. Small and Base weight files are 295,567,700 and 774,366,564 bytes. Each is additional to Qwen. |

Checked release files for CPython 3.12. [gliner2](https://pypi.org/project/gliner2/2.2.2/#files), [Transformers](https://pypi.org/project/transformers/4.57.6/#files) and [PEFT](https://pypi.org/project/peft/0.22.0/#files) publish platform-independent wheels. [ONNX Runtime](https://pypi.org/project/onnxruntime/1.32.0/#files), [spaCy](https://pypi.org/project/spacy/3.8.21/#files), [tokenizers](https://pypi.org/project/tokenizers/0.22.2/#files), [safetensors](https://pypi.org/project/safetensors/0.8.0/#files) and [SentencePiece](https://pypi.org/project/sentencepiece/0.2.3/#files) have Linux ARM64 wheels compatible with this Python version. Mail builds llama.cpp from source. ARM64 uses the repository's different PyTorch 2.11.0+cpu pin. Package availability alone cannot establish Pi instruction compatibility, peak memory or output parity. No Pi inference or image build was attempted.

## Original reference email

Same short workshop message and checked-in publication command. One observation per machine. The Pi column is the owner's 23 December measurement. The cloud column is a fresh run of the original script. Ingestion starts after construction and includes the first message. Neither is a steady-state percentile.

| Seconds except RSS | Pi 400, historical | Cloud, SD-01 |
|---|---:|---:|
| Load | 146.10 | 18.10 |
| Parse | 1.815 | 0.137 |
| Selection | 61.708 | 8.298 |
| Presidio within processing | 1.474 | 0.223 |
| Source sensitivity | 141.429 | 19.606 |
| Summary | 66.094 | 9.391 |
| Summary sensitivity | 137.365 | 23.371 |
| Embed and publish | 0.596 | 0.025 |
| Loaded ingestion | 410.52 | 61.07 |
| Search and open | 0.12 | 0.02 |
| Elapsed | 556.98 | 79.19 |
| Peak RSS, KiB | 2,568,688 | 3,238,372 |

Stage timers omit some orchestration. The earlier all-thinking Pi run took 583.02 seconds. The current Pi observation needs a 6.84-fold reduction to reach 60 seconds. The two sensitivity calls alone total 278.794 seconds. Removing their entire cost while keeping every other stage unchanged would still leave 131.726 seconds. This arithmetic explains why selection and summary need attention too. It does not estimate any candidate's Pi runtime.
