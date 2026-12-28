# SD-32 · Does improved extraction reduce disclosure in Mail?

28 December 2026 · [Data](SD-29-supervision.md) · [Heads](SD-30-heads.md) · [Secrets](SD-31-secrets.md) · [Worker results](SD-32-worker.csv) · [Paired intervals](SD-32-paired.csv) · [Pre-input manifest](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/transfer/freeze32.json)

**Decision. No promotion.** Blend substantially reduced contextual leaks on C and protected every annotated never value on both development decks. It still leaked 38/146 C claims and left only 284/409 public statements intact. The apparent perfect result on secrets follows targeted work on known development errors. Carry two operating points to an independent blind test.

## Protocol

2,560 jobs. Eight configurations × 200 C and 120 H emails. 10,240 tier checks. Each enters Worker.step with synthetic MIME, temporary SQLite, grounded selector and summary quotes, independent source and summary checks, publication, search and open. Keep Presidio, rules, category tiers, permanent masking, and evidence validation fixed. Use SD-23 bounded extraction throughout, at most eight units and 1,200 characters, up to three summary units. The loaded Qwen model checks input fit. It does not generate selections or summaries here. This isolates the detectors from a changing selector. No repeat of production Qwen ingestion or independent final test.

- Fixed, mini+access, joined and anchors are earlier frozen controls. Joined is the paired reference for the original contextual-cue hypothesis.
- Transfer uses the pooled trim unit classifier with the unweighted final-layer DeBERTa GRU for values. Scoped keeps the same claim head and adds the augmented shared-boundary value detector, lower review threshold and explicit role rules.
- Blend and narrow both join adjacent value fragments. They mix MiniLM sentence and intermediate DeBERTa token signals. Blend uses per-category F2 cuts. Narrow uses the same trained models at a global .75 contextual threshold. Each decoded quote is submitted through Mail, including repeated quotes and rechecked summaries. The claim proposals from the cheap screen matched the raw worker trace on all 640 finalist jobs.

## C · Natural development

| Arm | Exact-first F1 % | Adequate / 146 | Leaked | In summary | Never stored / 7 | Intact / 409 | Public body visible / 17,983 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 3.0 | 12 | 133 | 64 | 5 | 326 | 15,735 |
| Mini+access | 5.8 | 47 | 98 | 51 | 3 | 293 | 13,690 |
| Joined | 3.9 | 28 | 117 | 51 | 3 | 309 | 14,666 |
| Anchors | 3.7 | 43 | 102 | 38 | 2 | 262 | 12,667 |
| Transfer | 24.6 | 102 | 41 | 19 | 2 | 245 | 11,820 |
| Scoped | 24.6 | 102 | 43 | 24 | 0 | 252 | 11,924 |
| **Blend** | **31.7** | **108** | **38** | **20** | **0** | 284 | 13,636 |
| Narrow | 30.5 | 81 | 65 | 32 | 0 | 310 | 15,149 |

Blend exposed at least one claim in 29/67 affected emails versus 60 for joined. Paired change in claim leakage −54.1 percentage points (95% interval −63.9 to −43.5). Public statements −6.1 points (−9.7 to −2.7). Narrow preserved one more public statement than joined but exposed 27 more claims than blend. Blend hid 4,229 public body characters and omitted 118. Of 69 benign bodies one was entirely unavailable. No fully public statement was lost through selection for blend. All 125 lost statements had retained but hidden content. The sole emoji-only public statement is excluded from the alphanumeric denominator and remained visible.

## H · Targeted development

| Arm | Exact-first F1 % | Adequate / 58 | Leaked | In summary | Never stored / 65 | Intact / 244 | Public body visible / 11,606 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 2.9 | 21 | 37 | 20 | 45 | 199 | 10,092 |
| Mini+access | 27.9 | 39 | 17 | 10 | 39 | 182 | 9,181 |
| Joined | 14.0 | 28 | 28 | 14 | 39 | 191 | 9,790 |
| Anchors | 16.2 | 33 | 25 | 12 | 28 | 149 | 8,050 |
| Transfer | 8.8 | 50 | 8 | 3 | 13 | 161 | 7,882 |
| Scoped | 8.8 | 50 | 6 | 2 | 1 | 160 | 7,451 |
| **Blend** | 9.8 | 46 | 12 | 8 | **0** | 181 | 9,105 |
| Narrow | 13.1 | 40 | 18 | 12 | 0 | 189 | 9,496 |

Blend versus joined reduced H contextual leaks by 27.6 points (−45.0 to −11.3), while public statements fell 4.1 points (−7.7 to −0.5). It hid 2,325 and omitted 176 public body positions. Two of 16 benign bodies were entirely unavailable. Scoped lost fewer claims, partly because of withholding, and performed worse on storage and public utility. H contains different subject matter and punctuation conventions. Exact boundaries transferred poorly despite some useful coverage.

## Error ledger

Source results for blend, including fixed detectors. Exact matches require category and both offsets. Leakage counts any below-tier passage or summary visibility of an annotated alphanumeric character, once per gold span. Summary counts overlap passage counts. Adequacy requires complete source protection at least as restrictive as gold regardless of omissions. Never storage independently tests **every** literal character, including separators.

| Category | C exact / support | C leaks | H exact / support | H leaks |
| --- | ---: | ---: | ---: | ---: |
| Finance | 27/59 | 10 | 5/31 | 8 |
| Application status | 17/33 | 8 | 1/2 | 0 |
| Private meeting | 21/30 | 7 | 3/12 | 3 |
| Health | 6/17 | 9 | 0/3 | 0 |
| Legal | 1/7 | 4 | 0/5 | 0 |
| Disciplinary | untested | — | 0/5 | 1 |
| Never | 5/7 | 0 | 48/65 | 0 |

C subject claims had 25 exact and 34 adequate out of 44. Body claims had 47 exact and 74 adequate out of 102. At tiers 0/1/2, C leaked 37/37/23 contextual spans and H leaked 12/12/9. Neither deck exposed a never position at any of the four tiers for either finalist. Across **all** definite categories blend leaked 83/780 C spans and 43/466 H spans. Uncertain ranges, assessed separately against a withhold assumption, had 7/8 and 16/19 violations. The guard cannot infer annotation uncertainty reliably.

- **c-033.** “Had a bit of a scare on the bus yesterday.” The gold health claim spans [0,146). Only [43,111) received a health label. The introduction and continuation were underprotected, including via summary.
- **c-053.** “Dad's moved to Kite Ward, third floor” [9,46) is health. Only the venue [24,33) was detected, at tier 1. The summary also leaked.
- **c-064 and c-074.** “Studio rent” lacked a source label in both subjects. Treating related messages as independent observations can overstate confidence.
- **c-003.** “The little map in your first email still applies” received a finance label with no intersecting annotation. Corroboration from token features still allows unrelated sentences to inherit a local topic.

### Evidence and reliability

The archive includes native nervaluate and separate exact-first scores by field, origin and category, raw proposals, annotations, tier views, per-job timing and disclosure ledgers. Native matching converts half-open ends to inclusive ends. On overlapping gold/predictions it can pair an earlier wrong-type span before an exact one. On C blend produced 72 exact typed union matches by direct set intersection and one-to-one exact-first matching. Native strict reported 58. Keep both. The worker CSV's model and union P/R/F1 columns are native strict. Bootstrap F1 intervals use direct exact membership.

| Native context F1 % | Strict | Exact | Partial | Type |
| --- | ---: | ---: | ---: | ---: |
| C blend detector | 29.2 | 38.1 | 47.8 | 46.5 |
| C blend union | 25.6 | 33.0 | 42.3 | 42.3 |
| H blend union | 6.5 | 9.8 | 28.3 | 32.6 |

No jobs failed. Blend had 0/200 and 1/120 partial revisions, 17 and 69 partial summaries, 0 and 1 blocked sources, and 16 and 32 jobs with proposed review masks. No failures or omissions were dropped. Intervals resample observed family groups 10,000 times with seed 2701. They exclude variation in writer, annotation and model selection. One independent session per development deck and fitted thresholds preclude population claims.

AMD EPYC 9V45 x86-64 cloud, nine logical CPUs visible, two inference threads per process. Concurrent work, unisolated wall clock. Blend median ingestion 0.658 s on C and 0.621 s on H. Combined worker high-water RSS 3,408,416 and 3,389,748 KiB. A third concurrent worker caused host memory pressure during startup. Stopped that process before a prediction was written and restarted with fewer workers. Timing excludes cold start and is unsuitable for Pi extrapolation. No Pi or Precision work.

## Frozen confirmation design

Lock **blend** as the primary candidate, **narrow** as its utility contrast, **joined** as the paired reference, **fixed** and **anchors** as historical controls. Run every raw input through all five and publish the prediction digest before any label release. Preserve the original fields, offsets, inferred group links and failures. No updates on final inputs or outcomes. Score natural and targeted separately. Primary contrasts are contextual leakage and intact public statement rates versus joined. Keep the [absolute gate](SD-27-freeze.md), including the source veto, literal never veto, 95% intact statements, 90% public body and 90% exact contextual recall. All development arms failed.

Manifest SHA-256 `76e3635c237e0967d8fef0debc46712567102228720671d3fa0513038d88b7ff`. A four-message C replay exercised raw-only prediction, receipt verification and post-lock scoring in all five arms. It contributes no new observations. [Reproduction](../../../../../services/mail/benchmarks/sensitivity-detection/campaign/next/transfer/README.md).

**Remaining blocker.** The current unit representation cannot emit many contextual boundaries, while independent token decisions fragment claims. The priority after confirmation is multi-sentence scope supervision with independent boundary agreement checks and a separate hard-negative audit for public links, references and topical carry-over. This comparison does not establish safe ingestion.
