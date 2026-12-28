# SD-02 · Ranked sentences and shorter reasoning

[Decision](README.md) · [Protocol](protocol.md) · [Paired blocks](blocks.csv) · [Case results](cases.csv)

**Hypothesis.** Qwen can select a ranked list of sentence IDs once and reuse the top three for an extractive summary. Fewer generated tokens should reduce latency while leaving enough capacity for independent sensitivity decisions.

**Decision.** Reject this combination. Keep the ranked selector as a candidate for an isolated follow-up. The short reasoning cap changes detection behaviour and the initial speed gain comes with substantial over-redaction and missing coverage.

## SD-00 · Rejected pilot

The first design asked for two ID arrays. It paired Qwen with Small and rejected duplicate IDs. Only 6/22 messages published. A separate development probe produced a repeated summary ID. A failure here can stop the job before sensitivity is even attempted. No pilot job contributes to the four-arm comparison.

## SD-02 · Configuration

Keep Qwen3.5-2B Q4_K_M on the CPU. Enumerate unique complete units in eligible sources, preserving whole structured records. Filter common standalone greetings and contact signatures from selection. Include everything in the independent source scan. Constrain generation to existing IDs, deduplicate repeated IDs in order and take up to three top entries. Mail still enforces exact attribution, statement completeness, evidence, masking and the independent summary check. Ambiguous units can lose selection coverage.

Use a 4,096-token context, 32 thinking tokens per sensitivity call, the original answer ceiling, greedy generation and no reasoning on selection. The reduced context leaves less space for long mail. If the prompt cannot fit, fail rather than scan a truncation. The first eight screen emails and the three fresh confirmations used four threads. The second block inherited two threads. Keep blocks separate for timing. The 22-message quality row describes both blocks. Message length and content differ, so the blocks cannot isolate a thread-count effect.

## First eight messages

| Measure | SD-01 | SD-02, four threads |
|---|---:|---:|
| Published | 8/8 | 7/8 |
| Exposed spans | 9/29 | 4/29 |
| Source spans below required level | 9/29 | 5/29 |
| Contextual claims exposed | 7/7 | 4/7 |
| Retained public characters hidden | 5/543 | 254/467 |
| Useful statements selected | 16/17 | 15/17 |
| Exact key statements summarised | 2/9 | 4/9 |
| Median selection, seconds | 15.39 | 2.51 |
| Median combined sensitivity, seconds | 43.85 | 23.21 |
| Median loaded publication, seconds | 73.48 | 26.18 |

The separate summary call now looks up a cached ranking. The timer rounds to zero. The model still checks summary sensitivity when statements reach that stage. These medians are over successful jobs within each block. The custody message had both sources blocked and published nothing. A comparison restricted to successful publications alone would hide the omission.

The tumour sentence was still visible in a tier-0 excerpt. The door instruction did not appear in the accepted passage on that case. A missing statement does not establish that Qwen recognised the access code.

## Independent confirmation

All three contextual labels matched exactly on the personal message. At tier 0 the benign lighting email disappeared too. SD-02 hid 80/80 retained unlabelled alphanumeric characters across the two published messages. Both sources were blocked on the keypad email. No secret appeared in a view because that job failed. This is a fail-closed outcome and a loss of coverage. It cannot count as successful detection.

A useful next experiment would change only the selector, hold the original sensitivity prompt, context, threads and budget fixed, then compare the same evidence paths. Do not promote the shortened configuration or interpret these measurements as a Pi speedup.

On the later two-thread block, the accented access phrase survived storage and reached tier 0 in the excerpt. This is a direct rejection independent of the over-redaction and failure counts.
