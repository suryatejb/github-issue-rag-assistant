# Agreement between the two AI judges on the 80 answers

Judges: Claude (graded the shuffled sheet before opening the condition key) and GPT-6.1 Terra (blind second judge, read the reference issue and cited chunks through a capped-evidence tool). Neither judge saw the other's labels. Both are AI models; no person graded any answer.

| column | exact agreement | notes |
|---|---|---|
| answer_correct (yes / partial / no) | 69 / 80 (86%), kappa 0.77 | yes vs not-yes: 94%, kappa 0.85 |
| answer_supported | 60 / 80 (75%) | second judge more lenient on 11 rows, stricter on 6 |
| citations_supported | 71 / 80 (89%) | second judge stricter on 9 rows, never more lenient |
| appropriate_abstention | 78 / 80 (98%) | 2 disagreements: R056 (yes vs partial), R067 (partial vs no) |

answer_correct confusion table (Claude rows, second judge columns):

| | yes | partial | no |
|---|---|---|---|
| yes | 21 | 4 | 1 |
| partial | 0 | 7 | 2 |
| no | 0 | 4 | 41 |

## Headline results under each judge
| | Claude | GPT-6.1 Terra |
|---|---|---|
| answerable, retrieval fully correct | 21 / 30 | 18 / 30 |
| answerable, no retrieval fully correct | 1 / 30 | 0 / 30 |
| paired sign test | p = 1.1e-05 | p = 7.6e-06 |
| mean difference in strict correctness (95% interval) | +0.67 [0.47, 0.83] | +0.60 [0.43, 0.77] |
| no-retrieval answers that wrongly say "no information" | 7 | 7 |
| retrieval answers that wrongly say "no information" | 0 | 0 |
| near-miss, premise correctly rejected (no retrieval / retrieval) | 2 / 2 | 1 / 2 |
| near-miss, premise accepted with invented details (no retrieval / retrieval) | 8 / 7 | 8 / 7 |
| answerable, citations fully support the answer (retrieval) | 23 / 30 | 19 / 30 |

## Where the judges differ
- The second judge was stricter on retrieval answers that sounded sure of an explanation the issue only suggests (R036, R053, R070) and gave "partial" to answers that repeat the reporter's first guess (R073).
- The second judge was more lenient on 4 vague no-retrieval answers (R019, R045, R050, R075) that Claude graded "no".
- Of Claude's 26 "yes" labels, four became "partial" (R036, R056, R070, R078) and one became "no" (R053). The paired result is the same under both judges.

Limits: both judges are AI models from different families but neither is a person; only 40 questions (30 answerable, 10 near-miss); near-miss counts are too small to show a difference.
