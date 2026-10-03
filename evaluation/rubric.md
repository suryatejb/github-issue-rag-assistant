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

- Pool the top ten issues from BM25, semantic, and hybrid retrieval.
- Remove duplicates before judging.
- Both teammates should judge some overlapping queries and resolve disagreements.
- Keep notes short and specific when a result is only partially related.
