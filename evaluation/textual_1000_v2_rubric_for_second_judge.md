# Grading rules for the second (blind) judge

You are an independent judge. You must not open or use any other judgment file (for example textual_1000_v2_ai_judgments.csv, the judgment summary, the spot-check sheet, or the older textual_1000_ai_draft / provisional judgments). Judge each pair yourself.

## Input
- Pairs: the unique (query_id, issue_number) pairs in textual_1000_v2_pool.csv (354 pairs).
- Questions: textual_1000_v2_queries.jsonl.
- Evidence: the frozen raw snapshot (issues.json and comments.json). For every pair read the full issue body and ALL its comments. Do not judge from titles or snippets.

## Relevance (per question and issue)
- 2: the issue's text (body or comments) contains information that answers the question, or the key part of it.
- 1: the same feature or bug area (same API, component and kind of problem), but nothing in the text answers the question as asked.
- 0: unrelated, or only the same widget or topic in a general sense.

## supports_answer
- true only if a correct, complete answer to the question as asked can be written from that issue's text alone. It requires relevance 2.
- Relevance 2 with supports_answer false means the issue covers the key part but not all of it.

## Questions that ask about something that does not exist
Some questions presuppose an option, argument or feature that may not exist. An issue about the same API or bug that does not address the presupposed thing is relevance 1, not 2. Give relevance 2 only if the text actually addresses what was asked.

## Other rules
- Ignore automatic FAQ-bot comments and sponsor-banner comments.
- For open issues, "answers" means what the reporter or a commenter states, not a confirmed fix.
- Judge every pair on its own; do not assume the issue the question was written from is the only relevant one.

## Output
Write a CSV with columns: query_id, issue_number, relevance, supports_answer, judge, notes.
- supports_answer is true or false.
- judge is "AI:" followed by the exact name of the model doing the grading.
- notes: at most 25 words giving the reason, quoting or pointing at the passage that decided it.
- One row per pair, all 354 pairs, no blanks.
