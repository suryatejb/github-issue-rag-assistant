# Grading rules used for textual_1000_v2_ai_judgments.csv

Judge: Claude (Sonnet 5.5), a single AI judge. The `judge` column says `AI:claude`. These are not human labels.

## Relevance (per question and issue)
- 2: the issue's text (body or comments) contains information that answers the question, or the key part of it.
- 1: the same feature or bug area (same API, component and kind of problem), but nothing in the text answers the question as asked.
- 0: unrelated, or only the same widget or topic in a general sense.

## supports_answer
- true only if a correct, complete answer to the question as asked can be written from that issue's text alone. It requires relevance 2.
- Relevance 2 with supports_answer false means the issue covers the key part but not all of it (for example it reports a symptom but gives no cause).

## Near-miss questions (tq31-tq40)
- These ask about something that does not exist. The anchor issue concerns the same API or bug, so it gets relevance 1, never 2.
- Relevance 2 would require text that actually addresses what was asked (for example an issue stating the option exists or does not). None was found.

## Other rules
- Automatic FAQ-bot comments and sponsor-banner comments carry no information and were ignored.
- For open issues, "answers" means what the reporter or a commenter states, not a confirmed fix.
- Duplicate or follow-up issues that state the same content as the source issue were also graded 2 (tq09, tq13, tq15, tq27, tq29).
- Metrics note: Precision@k counts grades 1 and 2 as relevant. Success@k needs a grade 2. Near-miss questions can never reach Success@k by design, so report answerable and near-miss questions separately.

## How the grading was done (limits)
- The 30 source issues and the 10 anchor issues were read in detail earlier, with their comments, when the questions were written.
- For the other pooled issues (about 300 pairs), the judge saw the title, the opening of the body, and the sentences of the body and comments that best matched the question's terms, from the frozen snapshot. It did not read each of those issues in full. An issue that answers the question in wording that shares no terms with it could therefore have been missed.
- Questions and judgments come from the same model family, so the judge may read answers into issues more generously than a person would.
- No second judge exists, so no agreement measure is available. Use textual_1000_v2_spotcheck_sheet.csv to check a sample by hand.
