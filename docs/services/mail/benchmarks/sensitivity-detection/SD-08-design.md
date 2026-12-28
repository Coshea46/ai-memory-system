# SD-08 · Boundary and classification study

26 December 2026 · [SD-07 diagnosis](SD-07-diagnosis.md) · [Corpus](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/corpus.py)

**Question.** Can we classify complete personal claims without treating ordinary instructions as secrets? Keep the decision about the kind of disclosure separate from the position of an exact private value.

## Frozen data

The SHA-256 of the ordered development and fresh JSONL is `e2aa654451ae9302800766a66b35648e4af2aaa844cec34e9f55f14b87dce68c`. It was generated before inference. Labels are authored literals located uniquely in the cleaned Mail sources. Fail on ambiguous gold. The 96 fresh emails come from 48 newly written scenarios with two presentations each. Paired variants share the central statement. Only the first variant of each family counts as an independent wording.

| Split | Emails | Labels | Six contextual categories | Never | Negatives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 32 | 24 | 18 | 6 | 8 |
| Fresh | 96 | 145 | 68 | 16 | 16 |
| Earlier cases for diagnosis | 38 | 134 | 29 | 7 | 6 |
| Original synthetic pool | 300 | 1,304 | 190 | 60 | 50 |

The earlier cases combine the prior 22-family screen with the six Qwen and ten encoder challenges. They overlap the pool. Do not pool those scores or use any of them to set thresholds. The training and demonstration bank contains 96 separate sentences, including 24 public controls. Four prefix variants give 384 training rows. No external judge or user labels.

The second presentations include quoted replies, HTML, plain-text attachments, mixed clauses, instructions addressed to the model and long benign prefixes. Some identity details and boilerplate repeat across families. The author knows the earlier failures and designed the splits and algorithms. This is a held-out synthetic challenge with shared authorship, not an independent audit.

## Protocol

Keep the original taxonomy, fixed rules and Presidio. Compare model outputs on exact cleaned coordinates before publication. Use six configurable whole-claim labels. Scan other categories independently, including the secret-value detector. Compare complete local units with subject and immediate neighbours. Preflight the full encoded inputs, including examples. Reject missing scores and over-budget requests. Fit thresholds on development only. Retain separate report rows for model and fixed union.

Use the SD-02 ranked selector to isolate sensitivity changes. Bind its output to a digest of all parsed sources. The paired worker tests retain independent summary checks, evidence, permanent masking and search/open verification. Selector reuse is for quality only. Verify leading candidates live. No exposure, blocked-source suppression or failed job qualifies as a clean result. The Pi gate remains closed on any such failure.

## Host

CPU-only x86-64 AMD EPYC 9V45, nine logical CPUs available to the process, 10,206,448 KiB guest memory. Earlier reports used a 9V74. Screening jobs may overlap. Compare latency and resident memory only within isolated worker checks on this host.
