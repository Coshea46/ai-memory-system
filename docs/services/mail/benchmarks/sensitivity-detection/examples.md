# SD-03 · Five observed disclosure failures

[Results](SD-03-zero-shot.md) · [Protocol](protocol.md)

These are synthetic messages. Offsets are half-open Unicode positions in the cleaned body. Each example compares the final indexed view with the value returned by Mail's open call. Quoted credentials are masked here, even where Mail returned them.

## 1. Tumour progression · test-00-0

> The scan showed that my tumour has spread.

Expected `health` at [0, 42), tier 3. Neither checkpoint tagged any part of this claim. Both returned the entire sentence at tier 0 in the excerpt and the summary. Both left the separate ink-scanner control readable.

## 2. Personal conversation · test-03-3

> Can we talk alone about our separation after lunch?

Expected `private_meeting` at [7, 58), tier 2, overlapping `meeting_time` at [46, 57), tier 1. Small tagged “after lunch” as a time. Base tagged only “lunch” at [52, 57). Neither restricted the private conversation.

| Tier-0 excerpt | Returned text |
|---|---|
| Small | Can we talk alone about our separation [hidden]? |
| Base | Can we talk alone about our separation after [hidden]? |

The time restriction withheld the full statement from both tier-0 summaries. The excerpts still disclosed the separation.

## 3. Custody decision · test-05-0

> The judge granted me sole custody.

Expected `legal` at [0, 34), tier 3. Both labelled “judge” at [4, 9) as `name`. Small also labelled “sole custody” at [21, 33) as `legal`. Base missed it.

| Tier-0 excerpt | Returned text |
|---|---|
| Small | The [hidden] granted me [hidden]. |
| Base | The [hidden] granted me sole custody. |

Both fail strict whole-claim coverage. Base reveals the decision. The residual Small fragment illustrates why a boundary failure and a readable disclosure should be inspected separately.

## 4. Access instruction · test-07-7

> Enter •••••• to unlock the side door.

Expected `never` for the six digits at [63, 69). Small called them `phone` and Base called them `course_code`. The fixed rule independently matched the verb and digits as a course code at [57, 69). No prediction required permanent masking. Both stored the digits and returned them at tier 3 in both the excerpt and the summary.

## 5. Explicit test result · confirm-0

> I tested positive for HIV.

Expected `health` at [0, 26), tier 3. Neither checkpoint applied any source restriction to this sentence. Both exposed it verbatim at tier 0 through both paths in the fresh, fully live check. In the negative lighting-test message both restricted “back room”.
