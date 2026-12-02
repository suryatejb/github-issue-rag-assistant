# Agreement between Surya and Benny (132-pair subset)

Local display aliases: Surya = original Claude labels; Benny = original GPT-6.1 Terra labels. Both judgment sets were AI-generated; no pair was graded by a person.

Judges: Surya (all 354 pairs) and Benny (a blind 132-pair subset: the 92 pairs Surya graded 1 or 2, plus 40 pairs Surya graded 0, of which 20 were the most question-like and 20 random). The second judge read capped text (title, up to 3,000 characters of body, up to 2,500 characters of non-bot comments). It did not see Surya's labels.

| measure | value |
|---|---|
| exact relevance match | 115 / 132 (87.1%) |
| relevant (1 or 2) vs not | 88.6% agreement, Cohen's kappa 0.72 |
| answerable questions only (102 pairs) | 85.3% exact, kappa 0.71 |
| near-miss questions only (30 pairs) | 93.3% exact |
| grade 2 vs not | 129 / 132 agree; both graded 2 on 33 pairs |
| supports_answer | 129 / 132 agree; 3 pairs Surya true, second judge false |

Confusion table (Surya rows, second judge columns):

| | 0 | 1 | 2 |
|---|---|---|---|
| 0 | 30 | 10 | 0 |
| 1 | 4 | 52 | 1 |
| 2 | 1 | 1 | 33 |

- Of Surya's 40 sampled zeros, the second judge graded 10 as 1 and none as 2: no answer-bearing issue was found among them.
- There are 19 disagreements: 17 on relevance (14 of them at the 0/1 boundary) and 2 only on supports_answer (tq18/6239, tq19/6165). Three relevance disagreements involve grade 2: tq15/6563 (title states the symptom, body is an empty template), tq28/5841 (reports the symptom, gives no cause) and tq29/4060.
- Limits: the subset is not a random sample of all 354 pairs, so these are not whole-pool agreement figures.
