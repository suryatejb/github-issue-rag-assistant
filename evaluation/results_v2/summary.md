# Textual v2 retrieval metrics

Judgment set A uses `textual_1000_v2_ai_judgments.csv`; set B uses `textual_1000_v2_judgments_secondjudge_override.csv`. Search used the verified frozen chunked snapshot, top_k=5, passage_candidates=15, and RRF constant 60.

## Answerable questions (n=30)

| Set | Mode | Precision@5 | nDCG@5 | Success@5 | Judged | Unjudged |
|---|---|---:|---:|---:|---:|---:|
| A | bm25 | 0.2867 | 0.6312 | 0.7333 | 150 | 0 |
| A | semantic | 0.3600 | 0.8409 | 0.9667 | 150 | 0 |
| A | hybrid | 0.3600 | 0.8528 | 1.0000 | 150 | 0 |
| B | bm25 | 0.3000 | 0.6385 | 0.7333 | 150 | 0 |
| B | semantic | 0.3667 | 0.8345 | 0.9333 | 150 | 0 |
| B | hybrid | 0.3733 | 0.8537 | 0.9667 | 150 | 0 |

## Near-miss questions (n=10)

Only Precision@5 is reported; grades 1 and 2 count as relevant. Success@5 and nDCG@5 are not reported for near-miss questions.

| Set | Mode | Precision@5 |
|---|---|---:|
| A | bm25 | 0.2000 |
| A | semantic | 0.4200 |
| A | hybrid | 0.4200 |
| B | bm25 | 0.2400 |
| B | semantic | 0.4200 |
| B | hybrid | 0.4600 |

## Paired bootstrap (30 answerable questions; 10,000 paired resamples; seed 20261206)

| Set | Metric | Contrast | Mean difference | 95% interval |
|---|---|---|---:|---:|
| A | ndcg_at_5 | hybrid - bm25 | 0.221660 | [0.108036, 0.348366] |
| A | ndcg_at_5 | semantic - bm25 | 0.209768 | [0.055797, 0.372189] |
| A | ndcg_at_5 | hybrid - semantic | 0.011892 | [-0.075576, 0.095895] |
| A | success_at_5 | hybrid - bm25 | 0.266667 | [0.133333, 0.433333] |
| A | success_at_5 | semantic - bm25 | 0.233333 | [0.066667, 0.400000] |
| A | success_at_5 | hybrid - semantic | 0.033333 | [0.000000, 0.100000] |
| B | ndcg_at_5 | hybrid - bm25 | 0.215179 | [0.106913, 0.338673] |
| B | ndcg_at_5 | semantic - bm25 | 0.195973 | [0.052647, 0.350847] |
| B | ndcg_at_5 | hybrid - semantic | 0.019206 | [-0.070814, 0.106442] |
| B | success_at_5 | hybrid - bm25 | 0.233333 | [0.100000, 0.400000] |
| B | success_at_5 | semantic - bm25 | 0.200000 | [0.033333, 0.366667] |
| B | success_at_5 | hybrid - semantic | 0.033333 | [0.000000, 0.100000] |

## Mode rankings by metric

- Answerable Precision@5: A `hybrid = semantic > bm25`; B `hybrid > semantic > bm25` - ranking differs.
- Answerable nDCG@5: A `hybrid > semantic > bm25`; B `hybrid > semantic > bm25` - same ranking.
- Answerable Success@5: A `hybrid > semantic > bm25`; B `hybrid > semantic > bm25` - same ranking.
- Near-miss Precision@5: A `hybrid = semantic > bm25`; B `hybrid > semantic > bm25` - ranking differs.

Per-question top-five issue order and relevance grades are in `per_question_results.csv` for both strata.

Validation: zero unjudged retrieved items. The project virtual-environment full suite passed (63 passed); focused evaluator tests passed (12 passed).
