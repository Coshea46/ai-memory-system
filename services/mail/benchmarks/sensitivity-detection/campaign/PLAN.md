# SD-08 promotion record

Frozen after 32 development emails. Fit a single threshold per variant across the six classes by maximum exact micro F2. Prefer the threshold closest to 0.5 in ties and the highest precision variant in F2 ties. See frozen.json. There are only 18 positives in development, so the winning thresholds may be brittle.

| Family | Chosen configuration | Dev TP / proposals |
| --- | --- | ---: |
| MiniLM | balanced logistic | 16/19 |
| GLiClass Edge | descriptions with context | 7/25 |
| GLiClass Base | short labels | 16/25 |
| GLiNER Small | descriptions | 14/21 |
| GLiNER Base | descriptions | 16/25 |
| NLI xsmall | target alone | 15/25 |
| NLI small | target alone | 13/22 |

Score all 25 frozen variants on fresh sources. Use each family winner on the earlier diagnostic cases. Repeat the three low-cost MiniLM variants on the 300 pool. Screen Qwen ID classification on fresh sources with four prompt conditions plus zero-shot value selection. Drop whole-quote and per-source variants on development failure. Compare broad and access-cued value capture.

Take the best development configuration from each architecture into worker replay with the access gate, plus fixed alone, access alone, MiniLM without access and the union of MiniLM and GLiNER Base with access. If resources are constrained prioritise MiniLM and GLiNER Base. Use at least one live run with fresh indices 0, 11, 24, 39, 52, 67, 78 and 93. No threshold changes on these cases.
