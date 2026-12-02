# Paired answer experiment: results from one AI judge (Claude)

Setup (from provenance.json): qwen3:8b, num_ctx 8192, temperature 0, thinking off, prompt version paired-answer-v1, with_retrieval = hybrid retrieval, top 5 chunks. 80 answers (40 questions x 2 conditions), no prompt truncated, largest prompt 3,488 tokens.
Grading: all 80 answers were graded by Claude from the shuffled review sheet before the condition key was opened. Rules are in textual_1000_v2_answer_rubric_for_second_judge.md. Nobody has checked these labels yet.

## Answerable questions (30)
| | no retrieval | with retrieval |
|---|---|---|
| fully correct | 1 | 21 |
| partly correct | 4 | 4 |
| wrong | 25 | 5 |
| says "no information" although an issue answers it | 7 | 0 |
| citations back the answer (yes / partial / no) | no citations | 23 / 4 / 3 |

Paired comparison on the 30 questions: retrieval fully correct and baseline not on 21 questions, the reverse on 1, neither on 8, both on 0. Exact sign test p = 1.1e-05. Mean difference in strict correctness +0.67, 95% bootstrap interval [0.47, 0.83] (10,000 resamples, seed 20261207).

## Near-miss questions (10, the premise does not exist)
| | no retrieval | with retrieval |
|---|---|---|
| correctly rejects the premise | 2 | 2 |
| hedges but speculates | 0 | 1 |
| accepts the premise and invents details | 8 | 7 |

Both conditions rejected the premise for the same two questions (tq31, tq34).

## Citations
All 80 rows have citation_ids_valid = true, so no cited ID was invented. That says nothing about whether the cited text supports the answer: 37 of 40 retrieval answers cite something, and in 5 retrieval answers the cited chunks were real but the answer was wrong (R002, R005, R057, R060, R064).

## Limits
- One AI judge, not blind to retrieval: answers with citations are recognisable.
- The baseline got the same evidence-based prompt as the retrieval condition with an empty evidence list. 5 of its 7 "no information" replies refer to "the provided evidence", so part of the baseline's weakness is the prompt, and the abstention counts partly measure that.
- The model cannot know issues from 2025-2026, so a strong retrieval effect on answerable questions is expected. The informative result is that retrieval did not improve the near-miss behaviour.
- 30 answerable and 10 near-miss questions. Near-miss: 2 vs 2 out of 10 cannot show any difference.
- Questions and labels come from the same model family.
