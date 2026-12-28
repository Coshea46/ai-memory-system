# SD-15 · Live worker verification and decision

26 December 2026 · [Times](SD-15-live.csv) · [All worker counts](SD-15-policy.csv) · [Native source scores](SD-15-native.csv) · [Reproduction](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/README.md)

**Decision.** No Pi run. No configuration met the privacy gate. The smallest trained classifier is the most useful baseline for follow-up. The extra GLiNER heads have real recall benefits, large public losses and a RAM problem on this host.

## Scope and checks

The new splits contain 32 development emails, 96 initial challenges, 60 access cases, 72 transfer cases and 84 boundary cases. That is 344 new synthetic emails, including paired versions and deliberately repeated details. The original 300 pool and earlier 38 diagnostic messages overlap. Keep them separate. No user labels, inbox or external inference. The main Mail code remains at the SD-01 baseline.

- 2,238 paired worker jobs used digest-bound selector outputs. These include 180 diagnostic oracle jobs. All completed, none blocked sources, and each had the same fixed source annotations as its matched fixed control. A completed job can expose protected material.
- 32 further live jobs ran the Qwen selector, both sensitivity scans where required, evidence rendering, SQLite publication, MiniLM embedding and tiered search/open. All 32 matched the replayed scans, revisions, views and opened results.
- Verification checked 12,954 worker annotation offsets across 9,737 source and summary records. A second score pass reproduced the files byte for byte. The development cutoff tables and four fixture hashes reproduced. See verified.json in the evidence archive. The native table here gives all four schemes for the 96-message source comparison. The archive includes every stage and category, model-only and union, plus the separate exact-first counts.
- The first live shell run reported a parsing error after all 32 responses had been written. The launcher was edited during that run. After a syntax check the complete batch was repeated with the script unchanged. All 32 outputs agreed across attempts. Timings below use only the clean repeat. The archive retains the first attempt separately.

## Cloud timing

Linux x86-64 AMD EPYC 9V45, nine logical CPUs available, 10,206,448 KiB guest RAM, no GPU or swap. Qwen3.5-2B Q4_K_M, two threads, context 8,192, SD-02 joint ranking. Same eight frozen messages per arm in separate serial processes. Load includes model setup and verification. Cold includes load plus first ingestion, without flushing the OS cache. Warm is the median of seven further ingestions. Rate is seven divided by total warm ingestion time, converted to hours. It excludes fetching and search. Peak is process high-water RSS including selector, fixed detectors and embedding. Earlier screening jobs overlapped and supply no controlled speed comparison.

| Fixed plus | Load s | Cold s | Warm s | Selector s | Source / summary scan s¹ | Peak GiB | Warm jobs/h |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Nothing | 15.87 | 17.91 | 2.59 | 2.25 | <.001 / <.001 | 3.12 | 1,373 |
| MiniLM + access | 14.46 | 16.70 | 2.57 | 2.19 | .014 / .007 | 3.11 | 1,318 |
| Both + access | 21.42 | 24.64 | 3.56 | 2.31 | .547 / .311 | 4.66 | 1,008 |
| Both + entities + access | 18.87 | 23.45 | 4.77 | 2.13 | 1.248 / 1.118 | 4.66 | 669 |

¹ Sensitivity adapter time only. The CSV also separates parsing, Presidio inside the real job, summary selection retrieval, embedding/publication and four-tier search/open. Medians do not add. The 0.02-second difference between the first two rows is too small to support a speed claim.

The x86 RSS figures are a warning for a 4 GB device. Memory mapping, allocator behaviour and ARM libraries differ. The historical 410.52 seconds on the Pi used another workload and pipeline. This run establishes no Pi speedup and cannot establish a 60-second budget.

## Trade-off and next test

1. **Keep MiniLM plus access as the inexpensive comparator.** It exposed 17/145 labels and retained 103/112 public statements in SD-11. The boundary control in SD-14 prevented 11 additional leaks on 72 claims and restored 15 of 102 public statements relative to ordinary MiniLM. Check it on independently varied connectors and misleading follow-ups before treating the gain as general.
2. **Retain the two-head GLiNER combination as a recall diagnostic.** In SD-11 it reduced exposure by 7.6 percentage points relative to MiniLM but reduced public statement availability by 37.5 points. Approximate paired 95% family-bootstrap intervals were −14.5 to −2.2 and −46.7 to −28.0 points. In the new transfer pairs the exposure difference narrowed to one label out of 36. The additional heads cost 52 of 108 public statements there.
3. **Prioritise scoped abstention and better evidence boundaries.** Test an access-instruction detector that withholds the affected passage when no exact value can be grounded, including when the cue and value cross sentences. Include near-neighbours in the same test. Gate candidate recall separately from acceptance using SD-12. Keep fixed protections and independent summary checks. Require zero prohibited disclosures, zero retained never values and explicit accounting for omissions before timing on the target.

Intervals use 10,000 paired resamples of scenario families, seed 20261226. They describe variation within this authored sample and do not correct for multiple comparisons, repeated phrases across families, or shared authorship. The six-label classifiers do not cover all 19 categories independently. A taxonomy change needs new descriptions, examples or training rows and a fresh check.
