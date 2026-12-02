# Judgment summary (AI judge, 354 pairs)

| group | pairs | grade 0 | grade 1 | grade 2 |
|---|---|---|---|---|
| all | 354 | 262 | 57 | 35 |
| answerable (tq01-tq30) | 262 | 195 | 32 | 35 |
| near-miss (tq31-tq40) | 92 | 67 | 25 | 0 |

- supports_answer is true on 34 pairs. One pair is grade 2 with supports_answer false (tq28, issue 5841: symptom reported, no cause).
- All 30 source issues appeared in the pool and were graded 2.
- Five questions have a second grade-2 issue (duplicates or follow-ups): tq09 (6740), tq13 (6378), tq15 (6561), tq27 (5899), tq29 (6749).
- No near-miss question received a grade 2, which is consistent with them being unanswerable from the snapshot.
- Borderline calls (flagged for a person to look at): tq09/6740, tq20/6064, tq28/5841, tq29/6749, tq38/6749.
- Answerable questions have on average 8.7 pooled issues of which about 1.2 are grade 2, so Success@5 and nDCG@5 rest on very few relevant items per question.

Files: textual_1000_v2_ai_judgments.csv (feeds evaluate.py), textual_1000_v2_rubric.md, textual_1000_v2_spotcheck_sheet.csv (22 rows, blank labels, for a human check).
