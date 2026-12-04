# Results package

Saved labels are AI-generated. The user reports independent human agreement with Claude, but individual human review records were not supplied.

## Setup

The saved input contains 354 pooled pairs. Source: [setup_facts.csv](./setup_facts.csv).

## Retrieval metrics

Set A nDCG is 0.6312 for BM25, 0.8409 for semantic, and 0.8528 for hybrid. Source: [retrieval_metrics.csv](./retrieval_metrics.csv).

## Retrieval intervals

Intervals are percentile bootstrap intervals for individual modes; resampling is paired across modes. Source: [retrieval_intervals.csv](./retrieval_intervals.csv).

## Paired bootstrap

Paired differences and intervals were recomputed from saved grades and checked against the saved bootstrap table. Source: [paired_bootstrap.csv](./paired_bootstrap.csv).

## Near-miss precision

Near-miss retrieval is summarized using precision only. Source: [near_miss_precision.csv](./near_miss_precision.csv).

## Answer outcomes

On answerable questions Claude judged 1 baseline and 21 retrieval answers fully correct; GPT judged 0 and 18, respectively. Source: [answer_outcomes.csv](./answer_outcomes.csv).

## Citation support

Citation support is a judgment, distinct from citation ID validity. Source: [citation_support.csv](./citation_support.csv).

## Judge agreement

Exact relevance agreement was 115 of 132 reviewed pairs. Source: [judge_agreement.csv](./judge_agreement.csv).

## Judge confusion

Confusion counts compare the two AI judges. Source: [judge_confusion.csv](./judge_confusion.csv).

## Recorded agreement comparison

The answer-correctness kappa is recorded as 0.77, but recomputes to 0.764643 from the judgment rows. Source: [agreement_report_comparison.csv](./agreement_report_comparison.csv).

## Per-question results

The table combines saved ordered issue grades and paired answers. Source: [per_question.csv](./per_question.csv).

## Retrieval figure

Source: [retrieval_intervals.csv](./retrieval_intervals.csv). Figures: [retrieval_metrics.svg](./retrieval_metrics.svg), [retrieval_metrics.png](./retrieval_metrics.png).

## Answer correctness figure

Source: [answer_outcomes.csv](./answer_outcomes.csv). Figures: [answer_correctness.svg](./answer_correctness.svg), [answer_correctness.png](./answer_correctness.png).

## Near-miss behaviour figure

Source: [answer_outcomes.csv](./answer_outcomes.csv). Figures: [near_miss_behaviour.svg](./near_miss_behaviour.svg), [near_miss_behaviour.png](./near_miss_behaviour.png).

## Judge confusion figure

Source: [judge_confusion.csv](./judge_confusion.csv). Figures: [judge_confusion.svg](./judge_confusion.svg), [judge_confusion.png](./judge_confusion.png).
