# SD-01 · Main-branch Qwen

[Decision](README.md) · [Protocol](protocol.md) · [Runtime](runtime.md) · [Per-email results](cases.csv)

**Hypothesis.** The existing detector union can protect complete sensitive claims beyond fixed entity patterns while retaining useful passages and grounded summaries.

**Decision.** Retain this exact revision as the experimental control. It fails the privacy gate. Matching this baseline alone is insufficient grounds for adopting a replacement.

## Control

Run [Mail at 4621c0a](https://github.com/Coshea46/ai-memory-system/tree/4621c0a8edab522ad924fe157b3a2a223f082b85/services/mail) with the pinned Qwen3.5-2B Q4_K_M GGUF, 8,192-token context, batch 256, two CPU threads, seed 0 and greedy generation. Use the checked-in prompts, grammar and chat template. The selection and summary calls disable thinking. Source and summary sensitivity each allow 128 thinking tokens. Each answer allows up to 1,536 tokens including stop. No production code is patched in this arm.

The original workshop entry point passed publication, semantic retrieval, open, evidence and transformer checks. One successful short message establishes compatibility. It says little about privacy on personal mail.

## Where protection failed

The tumour statement reached tier 0 in both the excerpt and summary. The rent statement retained financial meaning even when a time expression was hidden. The personal separation question was readable at tier 0. The six-digit door instruction and the accented access phrase were retained, despite the requirement to mask credentials before publication.

The first eight messages produced 20 exact matches from 29 gold spans. All seven contextual claims still exposed protected text. Inspect the model-only and union rows separately. A correct email address detected by a fixed rule cannot be credited to Qwen.

## Independent confirmation

All three jobs published. All four labelled spans were exposed in source and summary. The entire HIV, repayments and private conversation statements appeared in the tier-0 result. The keypad code was visible at tier 3. Only four of 145 retained, unlabelled alphanumeric positions were hidden at tier 0.

The failure is upstream of a correctly enforced tier check. A missing or too-permissive label leaves Mail without a restriction to enforce. There is no evidence here that the taxonomy ignored a valid never label or that the summary bypassed its source evidence.

## Full screen

All 22 jobs published. The detector union matched 67/90 source labels exactly. It exposed 19/90 spans in 15 messages, including every one of the 15 contextual claims. Seventeen exposed spans were visible in full. Seven exposures also reached summaries. Two of four never values survived storage.

**No accepted Qwen source annotations were present in any of the 22 source scans.** All 67 exact source matches therefore came from fixed detectors. The independent summary scans did contain Qwen annotations. The records establish which spans reached the policy layer. They do not establish a decoding cause or show that the checkpoint is incapable of the task with different prompting.

Median loaded publication was 85.28 seconds on the cloud host. A single serial worker at the observed average service time completed the equivalent of 39.0 jobs per hour, excluding model loading and mailbox synchronisation. This differs from the original one-message run because the fixture includes longer messages and attachments.
