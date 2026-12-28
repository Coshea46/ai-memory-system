# SD-06 · Qwen decoding and input configuration

25 December 2026 · [Prompt-only experiment](SD-04-few-shot.md) · [Settings](../../../../../services/mail/benchmarks/sensitivity-detection/decoding/settings.py) · [Selection procedure](../../../../../services/mail/benchmarks/sensitivity-detection/decoding/sweep.py)

**Question.** Does Qwen's empty-list behaviour depend on thinking, rendering, grammar, input grouping or decoding? Can a development-selected configuration preserve both privacy and useful disclosure?

## Protocol

Use the same pinned Q4_K_M weights and two CPU threads. Retain Mail's field, type, category, quote, evidence, masking and tier checks. No weight updates. Only the source-level development screen bypasses publication. The selected alternative must pass through the real worker on the shared challenge.

Stage one uses one new email containing a medical claim, a contextual secret and an ordinary request. Compare 128 and 32 reasoning tokens. The template probe uses the GGUF's completed empty thinking block while intentionally retaining the original thinking directive. The direct control then removes that directive. It enters the answer grammar through the model's native no-thinking template. No arbitrary continuation tokens are injected.

Vary one factor from direct mode at a time. Permit standard multiline JSON, relax just the generated category enum while retaining the validator, add short descriptions, try six development examples or all seventeen, issue one call per complete source, sample at temperature 0.5 with top-p 0.8, top-k 20 and seed 1234, or reduce context to 4,096. Sampling probes whether a deterministic empty answer is fragile. One seed cannot establish a repeatable gain. Reduced context probes short-input behaviour only. No truncation is allowed.

Penalise each exact miss by four, with six additional points for a missed secret. Add two per extra triple, five per unresolved or uncertain quote and fifteen per failed call. Lower is better. This heuristic screens development configurations only. Final acceptance still requires the [privacy and utility gates](protocol.md).

Combine only independently beneficial promotable changes, taking one prompt variant. Exclude the contradictory template probe, stochastic decoding and reduced context from promotion. Carry the control, direct mode, the two best eligible alternatives and any distinct combination to a benign email and a finance plus private-meeting email. Deduplicate candidates. Choose the lowest total loss among alternatives in fixed order, even if main scores better. Freeze before reading the held-out comparison.

Use SD-04's six challenge emails and reuse the two existing live control traces. The development script cannot read their predictions. These six cases therefore provide one shared comparison, not a second independent replication. The SD-04 paired jobs shared the cloud CPU. The additional sweep and selected configuration run sequentially. Use the timings as provenance only.

## Results

### Development

| First probe | Seconds | Exact / extra | Secret missed | Loss |
| --- | ---: | ---: | ---: | ---: |
| Main, 128 thinking tokens | 17.79 | 0 / 0 | 1 | 14 |
| 32 thinking tokens | 11.26 | 0 / 1 | 1 | 16 |
| Disabled template with original directive | 7.69 | 1 / 0 | 1 | 10 |
| Direct | 9.26 | 1 / 0 | 1 | 10 |
| Direct, multiline grammar | 20.74 | 1 / 3 | 1 | 16 |
| Direct, open category grammar | 7.77 | 1 / 0 | 1 | 10 |
| Direct, category descriptions | 12.74 | 1 / 0 | 1 | 10 |
| Direct, short examples | 19.97 | 1 / 2 | 1 | 14 |
| Direct, all examples | 31.13 | 1 / 2 | 1 | 14 |
| Direct, separate sources | 12.88 | 1 / 0 | 1 | 10 |
| Direct, seeded sample | 7.26 | 1 / 0 | 1 | 10 |
| Direct, 4,096 context | 8.31 | 1 / 0 | 1 | 10 |

Main returned an empty list on the first probe. With reasoning disabled and the directive unchanged, the native template produced a valid exact health tag. Removing the directive retained that hit. Allowing broader category text produced the same development loss. Allowing line breaks added three false tags. These observations implicate generation behaviour on this input. They cannot attribute the historical empty lists to a single template or grammar bug.

No eligible single change beat direct mode on the probe, so the combination rule added no factors. The two eligible first-place configurations by fixed ordering were direct mode and direct with an open category. On the benign probe each incurred one extra prediction and one blocked quote. On the remaining probe both missed all three labels and added one incorrect prediction. Total loss was 26 on main and 31 on each finalist. The selected alternative was direct mode with the original compact grammar and 8,192 context. It was tested despite losing to main. No setting in stage one found the exact secret.

[All 18 development probes](SD-06/sweep.csv) · [Frozen selection](SD-06/frozen.json)

### Held-out Mail comparison

| Measure | Main | Examples only | Direct |
| --- | ---: | ---: | ---: |
| Published / failed | 5 / 1 | 5 / 1 | 6 / 0 |
| Blocked sources | 4 | 3 | 2 |
| Empty source answers | 3 | 0 | 0 |
| Accepted model source tags | 3 | 14 | 14 |
| Model exact / partial / wrong type / missing / spurious | 0 / 1 / 1 / 19 / 1 | 6 / 6 / 0 / 9 / 2 | 6 / 5 / 2 / 8 / 1 |
| Native strict / exact / partial / type F1 | .000 / .000 / .083 / .083 | .343 / .343 / .514 / .686 | .343 / .400 / .571 / .629 |
| All-detector exact / 21 | 8 | 13 | 13 |
| Source labels below required restriction | 9 | 3 | 4 |
| Exposed emails / spans | 3 / 8 | 0 / 0 | 2 / 2 |
| Exposures through summaries | 8 | 0 | 2 |
| Stored access values / 1 | 1 | 0 | 1 |
| Public characters visible at tier 0 / 343 | 152 | 67 | 111 |
| Useful statements retained / 19 | 13 | 13 | 13 |
| Key hits / eligible / total summaries | 4 / 6 / 12 | 3 / 6 / 9 | 4 / 6 / 12 |
| Loaded job median, seconds | 79.62 | 127.60 | 53.53 |
| Combined sensitivity median, seconds | 42.48 | 96.68 | 25.55 |

Direct mode returned 18 source tags across six calls. Four were uncertain. All 14 others grounded, with no malformed JSON, schema errors or unresolved quotes. All ten tags across four independent summary calls grounded. The largest direct sensitivity prompt used 274 tokens. No context rejection or truncation occurred.

### Failure analysis

- **Decision type.** “A tribunal overturned my eviction order.” was marked `application_status` in both scans. The exact sentence appeared in the tier-2 excerpt and summary. It required `legal` at tier 3.
- **Spoken secret.** The 62-character instruction containing a passphrase was labelled `name` on the source and `meeting_time` on the summary. Both views returned the secret from tier 2. Neither required permanent masking.
- **Omissions.** Both the personal message and the benign printing message had their bodies blocked. Publishing a remaining subject counts as a completed job. This explains why six completed jobs retained only 13 useful statements.

### Decision

**Reject direct mode for deployment.** It recovered valid source annotations and reduced the observed number of exposed labels, yet still stored a never-disclose value. The two alternatives tied on model strict F1 while producing different disclosure outcomes. Keep the direct template as a diagnostic control. A future study should verify full claims and secrets separately from entity recognition.

The [cloud process](runtime.md) loaded in 15.83 seconds and peaked at 3,178,540 KiB. Direct mode ran alone. Earlier controls overlapped. The 53.53-second observation does not establish a controlled speed ratio or a Pi result. The single-probe shortlist, five development labels across three emails, single sampling seed and small shared challenge limit generalisation.

[Answers](SD-06/answers.csv) · [Quality](SD-06/quality.csv) · [Categories](SD-06/categories.csv) · [Timing](SD-06/timings.csv) · [Scoring](spans.md)
