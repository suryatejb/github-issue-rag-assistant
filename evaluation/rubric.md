# Evaluation Rubric

Use this rubric when judging the pooled retrieval results for each question.

## Relevance

- `0` = unrelated or misleading.
- `1` = related problem, but it does not give useful evidence for the question.
- `2` = closely related and provides useful evidence for answering the question.

## Answer support

- `supports_answer = true` only when the issue or comment actually backs up a proposed answer.
- Citation existence is not enough; the cited passage must support the claim.

## Notes

- Pool the top five issues from BM25, semantic, and hybrid retrieval by default. Increase `--pool-top-k` if the review workload allows.
- Remove duplicates before judging.
- Both teammates should judge some overlapping queries and resolve disagreements.
- Keep notes short and specific when a result is only partially related.

## Metrics

- The final judgment file must contain one resolved grade for each query/issue pair and at least one judgment for every evaluation query. Keep independent overlap labels separately for agreement calculations.
- Precision@k counts grades 1 and 2 as relevant; Success@k requires at least one grade-2 issue. nDCG@k uses all judged issues for the query to build its ideal ranking.
- Unjudged retrieved issues are scored as grade 0, but are counted separately as `unjudged_items`; they are not human-labeled nonrelevant. Complete the pool before interpreting metrics.
- If all judged grades for a query are 0, its nDCG is defined as 0. No-answer queries can therefore lower aggregate retrieval metrics for every system; report answerable and no-answer results separately.
- Judgment pools are incomplete samples of the corpus, so pool-based nDCG is an estimate, not a fully judged ground truth.
