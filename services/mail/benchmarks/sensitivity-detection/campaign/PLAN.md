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

## Transfer confirmation

The initial MiniLM and GLiNER Base results suggest complementary context errors, significant loss of routine information in the union and repeated address misses. Check those hypotheses on 36 new pairs of private and related public wording, five per contextual category and six for addresses. Freeze fixed, MiniLM with access, the two-classifier union with access and that union with the Base entity head. Use unchanged thresholds. Exclude these examples from training, retrieval and tuning. No claim that the addresses are representative of real mail. This challenge is motivated by already observed failures.

The ordered single-category Qwen control drops zero-shot (both development negatives flagged) and fixed (one exact claim). Run random and retrieval modes on the same fresh set. This is exploratory because the pair-index failure has already been observed.

## Common-cutoff sensitivity analysis

Before transfer inference, add the conventional 0.50 cutoff for MiniLM to the transfer worker only. Compare all 25 variants at 0.50 on the development and fresh source matrices to separate prompt changes from calibration differences. This additional check was prompted by GLiClass saturation. The choice of MiniLM for the additional transfer arm follows observation of fresh results at 0.50. Keep the 0.35 development selection and all original results unchanged.

## SD-14 boundary stress and SD-12 oracle

Freeze 24 scenarios across six categories in aligned, intra-unit and two-sentence form. Add six public topics in two forms. The cross-sentence gold is one claim including its qualification. Count leaks even when only part is visible and measure the useful public instruction independently. Use fixed only, MiniLM, and MiniLM plus Base classifications. Test each classifier configuration unchanged and with an extra comma-conjunction or dash split and an anaphoric join. Keep all thresholds and the access rule fixed. Do not use gold in regrouping.

For a separate diagnostic on the existing 60 access messages, give Gate only exact secret ranges, or add them to the normal proposal set without removing decoys. Compare the latter both with and without access. No threshold changes. These diagnostic-only runs see gold and cannot qualify for use.
