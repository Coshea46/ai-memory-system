# Mail benchmarks

No benchmark reports are indexed yet. For setup and existing offline checks, see [Mail models](../../../../services/mail/MODELS.md#offline-pi-checks-and-measurements).

## Adding a benchmark

Create one directory per benchmark named `YYYY-MM-DD-topic/`. Use the run date and a short, descriptive topic. Add a dated link here to the directory’s `README.md` with the question the benchmark answers.

Keep the overview short and link to separate Markdown files as needed.

| File | What to record |
| --- | --- |
| `README.md` | Question, scope, main finding and links to the supporting files |
| `report.md` | Method, comparisons, limitations and conclusions |
| `config.md` | Hardware, software versions, settings and command to reproduce the run |
| `manifest.md` | Code revision, model and dataset identifiers, sample counts and checksums |
| `metrics.md` | Metric definitions, units, denominators and measured values |
| `error-analysis.md` | Failure patterns and sanitised examples |

Include only files with evidence to share. Keep executable scripts in [services/mail/scripts/](../../../../services/mail/scripts/). Keep large generated artefacts such as model weights, datasets and raw logs outside Git. Record their identifiers in the manifest and omit private mail and credentials.
