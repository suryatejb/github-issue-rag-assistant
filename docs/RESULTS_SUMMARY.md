# Results summary (numbers to quote)

All labels were produced by AI models (Claude and GPT-6.1 Terra). [Add one sentence on the human check once its numbers are final.]

## One sentence
On 30 questions about 1,000 Textual issues, semantic and hybrid retrieval found an answering issue for 28 to 30 questions where keyword search (BM25) found one for 22, and adding retrieval to Qwen3 8B raised fully correct answers from 1 of 30 to 21 of 30, but retrieval did not stop the model from accepting false premises.

## Setup in one table
| item | value |
|---|---|
| Repository | Textualize/textual, snapshot collected 2026-11-30 |
| Collection | 1,000 issues, 3,749 comments, 4,749 passages; chunked to 8,055 passages of at most 255 tokens (993 passages split) |
| Search modes | BM25, semantic (all-MiniLM-L6-v2), hybrid (reciprocal-rank fusion, constant 60); top 5 issues |
| Questions | 40: 30 answerable (14 source issues closed, 16 open, seeded sample) and 10 near-miss (the asked-about option does not exist) |
| Relevance pool | 354 question-issue pairs (top 5 of each mode, deduplicated) |
| Answer model | qwen3:8b, context 8,192, temperature 0, thinking off; with retrieval: hybrid top 5 chunks; largest prompt 3,488 tokens |

## Finding 1: semantic and hybrid beat BM25 (30 answerable questions)
| mode | nDCG@5 | Success@5 | Precision@5 |
|---|---|---|---|
| BM25 | 0.631 (B: 0.639) | 0.733 = 22/30 (B: same) | 0.287 (B: 0.300) |
| semantic | 0.841 (B: 0.835) | 0.967 = 29/30 (B: 0.933) | 0.360 (B: 0.367) |
| hybrid | 0.853 (B: 0.854) | 1.000 = 30/30 (B: 0.967) | 0.360 (B: 0.373) |

A = Claude's labels, B = second judge's grades substituted on the 132 pairs it judged. Paired bootstrap (10,000 resamples, 30 questions), nDCG@5: hybrid minus BM25 +0.22 [0.11, 0.35] (A) and +0.22 [0.11, 0.34] (B); semantic minus BM25 +0.21 [0.06, 0.37] and +0.20 [0.05, 0.35]; hybrid minus semantic +0.01 [-0.08, 0.10] and +0.02 [-0.07, 0.11].
Reading: semantic and hybrid are clearly better than BM25. Hybrid versus semantic is not a reliable difference (one question out of 30 on Success@5). Precision@5 has a low ceiling because each question has only about 2.2 relevant issues in the pool.

## Finding 2: retrieval makes answers correct (30 answerable questions)
| | no retrieval | with retrieval |
|---|---|---|
| fully correct, Claude / GPT-6.1 Terra | 1 / 0 | 21 / 18 |
| wrong, Claude / GPT-6.1 Terra | 25 / 22 | 5 / 7 |
| says "no information" although an issue answers it | 7 | 0 |
| citations fully support the answer, Claude / GPT | no citations | 23 / 19 |
Paired difference in strict correctness: +0.67 [0.47, 0.83] (Claude), +0.60 [0.43, 0.77] (GPT); exact sign test p about 1e-05 under both.
Caveat: the model cannot know 2025-2026 issues, so a large effect is expected. Citation IDs were valid in all 80 answers, but valid is not the same as supporting: in 5 retrieval answers the cited chunks were real and the answer was wrong.

## Finding 3: retrieval does not stop false premises (10 near-miss questions)
| | no retrieval | with retrieval |
|---|---|---|
| premise correctly rejected | 2 (GPT: 1) | 2 |
| accepts the invented option and describes it | 8 | 7 |
Retrieval-condition Precision@5 on near-miss questions is 0.42 to 0.46 for semantic and hybrid: the system retrieves related-but-insufficient issues, which is exactly what invites a made-up answer. The workflow's abstention step was not exercised by this experiment (answers were generated directly, not through the graph).

## Agreement between the two AI judges
Relevance (132-pair subset): 115 of 132 exact (87%), kappa 0.72 for relevant versus not; 129 of 132 agree on grade 2 and on supports_answer. Answers (80): 69 of 80 exact (86%), kappa 0.77. Disagreements are mostly at the 0/1 boundary. The second judge never found an answer-bearing issue among the 40 grade-0 pairs it checked.

## Wording
Say: "on our 30 questions", "under both judgment sets", "AI-judged", "found no reliable difference between hybrid and semantic".
Do not say: "RAG is proven better", "hybrid is the best mode", "human-verified" (unless a number backs it), "the system abstains correctly".
