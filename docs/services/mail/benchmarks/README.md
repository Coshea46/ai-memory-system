# Mail benchmarks

The current target is `sensitivity-detection`. No experiment reports are indexed yet. Consider a separate `pi-performance` target only after reviewing the sensitivity detection quality results.

For existing offline checks, see [Mail models](../../../../services/mail/MODELS.md#offline-pi-checks-and-measurements). The [legacy benchmark script](../../../../services/mail/scripts/benchmark.py) stays in place until the benchmark implementation PR handles it.

## Organising experiments

Use the same descriptive target name in both trees. Keep experiment IDs and run dates inside the target, without a date prefix on the target directory.

- Put executable code in `services/mail/benchmarks/<benchmark-target>/`. Keep shared evaluation utilities at the target level and give each experiment its own subdirectory.
- Mirror the target in `docs/services/mail/benchmarks/<benchmark-target>/`. Give each experiment a separate Markdown report and link it here once published. Include the experiment ID, date and question in the index entry.

Group each report with its supporting files in the experiment’s directory. Include only files with evidence to share.

| File | What to record |
| --- | --- |
| `report.md` | Question, method, findings, comparisons, limitations and conclusions |
| `config.md` | Hardware, software versions, settings and command to reproduce the run |
| `manifest.md` | Code revision, model and dataset identifiers, sample counts and checksums |
| `metrics.md` | Metric definitions, units, denominators and measured values |
| `error-analysis.md` | Failure patterns and sanitised examples |

Keep large generated artefacts such as model weights, datasets and raw logs outside Git. Record their identifiers in the manifest and omit private mail and credentials.
