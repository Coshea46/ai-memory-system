# SD-07 · Reproduce the diagnosis

Use the [benchmark environment](../README.md). Extract the SD-04 to SD-06 evidence archive. Keep the original SD-01 to SD-03 annotation JSONL separate. The three paths below are the extracted follow-up folder, the original annotation file and a new output folder. Supply the saved SD-07 choices as a fourth argument for replay without inference.

```bash
bash services/mail/benchmarks/sensitivity-detection/diagnosis/run.sh \
  "$followups" "$original_annotations" "$out" "$saved_choices"
```

Omit the fourth argument to reconstruct selection and summary proposals with the pinned Qwen weights in `MAIL_MODELS_DIR`. This runs only the synthetic six-message challenge, with the benchmark offline guard, and verifies parsed-source digests. Run serially. The separate model answers are present only for sensitivity. Equality checks require matching scans, stored segments and original tier views before interpreting interventions. New proposals may diverge across hardware.

The output contains synthetic values in the choices file. Do not use the harness on inbox data. The published CSVs contain no message text. The `public` ledger keys are arm, sample, source index and zero-based Unicode offset. A blocked position was never published. Hidden means published but unavailable at tier 0. The ablation table counts public positions separately from sensitive labels. Read [the diagnosis](../../../../../docs/services/mail/benchmarks/sensitivity-detection/SD-07-diagnosis.md) for the intervention definitions and limitations.
