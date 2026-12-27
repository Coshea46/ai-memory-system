# SD-16 to SD-22 · sensitivity detection

[Decisions and metrics](../../../../../../docs/services/mail/benchmarks/sensitivity-detection/README.md) · [frozen protocol](PROTOCOL.md)

Use the Linux x86-64 Python 3.12 CPU setup in [the root benchmark](../../README.md) through Mail setup and MiniLM installation. GLiNER weights and the GLiClass overlay are unused here. Keep the virtual environment and `MAIL_MODELS_DIR` active. Run from the repository root.

```bash
python -m pip install scikit-learn==1.8.0 scipy==1.18.1 nervaluate==1.2.1
cd services/mail/benchmarks/sensitivity-detection/campaign/next
bash reproduce.sh "$work/evidence"
```

Use a new absolute path. The script runs serially and writes only new local evidence. Budget several hours, depending on hardware. Inference and rescoring use the SD-01 Linux network guard. The synthetic transport and per-job temporary database are built into the harness. No inbox, account, server, Docker, Pi or production database parameters. The same Qwen checkpoint selects passages and statements. Every claim and value model runs locally. Six one-vs-rest heads follow `corpus.CATS` in the parent directory. New labels require a benchmark mapping and an independently evaluated head. These experiments have no service configuration effect.

## Recheck a bundle

From this directory in an extracted bundle run `bash rescore.sh /absolute/path/to/out` on a writable copy. No weights required. Use the dependencies above with Mail core, Python 3.12, libseccomp and the pinned versions in runtime.txt. This recomputes the worker CSVs, annotations and checks from .worker files. The claim and value screens are separate inference outputs. Use reproduce.sh for a full rerun. Byte comparisons of refitted thresholds depend on the pinned stack. Live equality also depends on deterministic decoding on the same CPU backend.

- Start with summary.csv. A veto is enough to reject. Small live subsets check reproducibility only. results.csv contains the full counters. Blank dynamic counters in individual case rows mean zero. paired.csv uses 10,000 draws of whole topic groups with seed 2712.
- deck.jsonl includes calibrate and final. repeat.jsonl, probe.jsonl and transfer2.jsonl contain the later tests. Each carries a full synthetic MIME string and literal gold. Ground truth in *.annotations.jsonl is indexed into the exact cleaned text shown there, with zero-based Unicode offsets and exclusive ends. Repeated labels and no-annotation records are preserved. Summary truth is the intersection with its unique source evidence. A missing summary gets an explicit unscanned row.
- *.worker includes a configuration header and a row per attempted job. The generic Mail processor labels the adapter slot qwen. Use the arm in the filename and the relabelled annotation origin. The trace gives full candidate scores, hit lists and abstentions before processor grounding. `ranks.jsonl` and *.rank store parsed selector results with source digests. The worker does actual selection inference in live mode. It always runs detection and publication. Only ablation series share deterministic fixed Presidio calls by identical input text.
- *.ranges.csv gives per-label protection and disclosure by path. *.cases.csv includes public characters and useful statements even when not selected. *.policy.csv gives disclosure by category. *.native.csv and *.typed.csv provide the two span matchers, by component and stage. *.claims-* restrict them to six claim categories. native.csv combines all-category micro scores. See [matching definitions](../README.md).
- checks.csv validates fixed source identity, complete responses and live equivalence. flow.csv starts from the dedicated value head, prior to Mail grounding and fixed guards. base_hit counts exact candidate ranges. extended_hit includes new purpose-licensed options. hit counts exact accepted values. before_fallback and after_fallback count full alphanumeric coverage. false_action counts emails without any gold secret that triggered an action. The *.time.csv and raw timing fields are incidental diagnostics across concurrent cloud runs. Do not rank speed from them.
- The SD-17 matrix contains only contextual targets. In these source screens and *-values.csv, over counts alphanumeric positions outside the target subset, including other categories. Only worker availability excludes all sensitive labels. Use failures.csv with *.annotations.jsonl for exact examples. Treat credential-shaped strings as test literals and mask them in excerpts.

The archived SD-21/22 trace field `purpose[].licensed` uses Python truth semantics and may contain the nonempty candidate list that satisfied the condition. Use bool(value) when reading it. The mask and flow ledger are explicit. Earlier runs gained an additional completeness assertion on replay. verify.py checks stored source and summary candidates against independently regenerated expected intervals. inject.py exercises the assertion via real worker calls.
