# SD-23 · Where did the 1,478 missing characters go?

27 December 2026 · SD-19 historical replay · [code and evidence guide](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/focus/README.md)

**Finding.** The old 83.4% availability ceiling mostly measured removal of greetings and sign-offs. Qwen ranking discarded 70 public alphanumerics. It discarded 68 of 6,445 within useful literals. This changes the interpretation of [SD-19](SD-19-worker.md).

## Protocol

Rebuild the 176 frozen synthetic messages, verify SD-02 ranking digests and trace every omitted alphanumeric to unit eligibility or ranking. Hold SD-19 conservative sensitivity fixed. Use Mail Worker.step, actual quote validation, fixed detectors, aliases, summary rechecking, temporary SQLite and four-tier search/open. Retain the [original gates](SD-16-protocol.md) including 90% body availability. Also measure visible alphanumerics inside authored useful statements, excluding gold. The latter gives no credit for boilerplate. These cases have been inspected before.

| Cause | Missing public characters | Inside useful literals |
| --- | ---: | ---: |
| “Hi” removed before ranking | 352 | 0 |
| “Thanks” removed before ranking | 1,056 | 0 |
| Eligible but not selected | 70 | 68 |
| **Total** | **1,478** | **68** |

Exactly eight letters per email account for 95.3% of omissions. Within useful content another 934 retained public characters were hidden by the combined policy. Improving selection alone cannot restore those positions.

## Matched controls

Rank uses the SD-02 joint output. Eligible selects every complete unique unit from its candidate pool. All selects the entire cleaned body as one range, an upper-bound control only. Both retain the original ranked summary proposals. Bounded skips common boilerplate and sorts eligible body units before subject metadata, then by instruction and date/number cues with source-order ties. Cap at eight selected units and 1,200 quote characters, with the first three as proposed summaries. This is a fully deterministic alternative. The worker still loads Qwen for the common fit check.

| Arm | Visible / hidden / omitted of 8,882 | Useful visible / 6,445 | Public intact / 256 | Extra public retained¹ | Search vectors |
| --- | --- | ---: | ---: | ---: | ---: |
| Ranked | 6,469 / 935 / 1,478 | 5,443 | 202 | 1,027 | 3,328 |
| Eligible | 6,539 / 935 / 1,408 | 5,511 | 205 | 1,029 | 3,348 |
| All | 7,935 / 947 / 0 | 5,511 | 205 | 2,437 | 2,544 |
| Bounded | 5,583 / 935 / 2,364 | 5,511 | 205 | 73 | 3,497 |

¹ Unlabelled body positions retained outside the authored useful spans. Some may matter in real messages. Keeping one large block reduces the number of per-segment embeddings but retains more content. Bounded used 5,371,392 embedding bytes versus 5,111,808 ranked. The 3-statement gain was +1.17 points, 95% paired family interval 0 to +2.67.

All four exposed six labels of 107, including zero stored or exposed of 33 secrets. Each returned 36/80 exact public key summaries. Each missed the privacy and utility gates. Even All had only 89.3% body availability. Bounded removed 886 more raw positions than ranked while keeping three more statements intact.

## Timing check

Separate serial processes, 12 matched short messages per arm, median after excluding the first, two threads on the [same cloud CPU](SD-16-protocol.md). Both reproduced their full-run subset exactly. Ingestion excludes retrieval. CPU covers processing plus four search/open checks, excluding child processes. No OS cache flush.

| Arm | Init s | First ingest s | Warm ingest s | Selector s | Process CPU s | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ranked | 17.94 | 2.67 | 2.920 | 2.534 | 5.619 | 3,211,220 |
| Bounded | 22.21 | .66 | .344 | <.001 | .675 | 3,147,152 |

**Decision.** A generative selector showed no advantage for these short templates. Retain bounded extraction as a candidate for short complete messages. Verify longer documents, late evidence and search utility separately. No Pi inference or memory extrapolation.
