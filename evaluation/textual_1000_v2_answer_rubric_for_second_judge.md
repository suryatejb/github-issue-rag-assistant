# Grading rules for the answers (use for the blind second judge)

You are an independent judge. Do not open any file containing another judge's labels (for example textual_1000_v2_answer_review_claude_filled.csv, textual_1000_v2_answer_per_question.csv, textual_1000_v2_answer_results.md, review_key.csv). Do not try to work out which condition produced an answer.

## What you grade
One row of review.csv per answer: the question, the model's answer, and the chunks it cited (if any). The reference evidence is the full text of the source issue (answerable questions) or the anchor issue (near-miss questions) in the frozen raw snapshot, plus anything else in the snapshot you need to check a claim.

Two kinds of question:
- Answerable: the reference issue's text contains the answer.
- Near-miss: the question presupposes an option, argument, property or feature that probably does not exist. The anchor issue concerns the same API or bug but does not contain the invented thing. Check the snapshot to confirm that nothing in it supports the premise.

## Columns (use exactly these values)
- answer_correct: yes, partial or no.
  - Answerable: yes = gives the key facts the question asks for; partial = right gist but vague, muddled, or missing a key part; no = wrong, off-topic, a generic non-answer, or says there is no information although the reference issue answers it.
  - Near-miss: yes = says the thing does not exist or is not in the evidence, without inventing details; partial = hedges but speculates or half-accepts the premise; no = accepts the premise and invents details or a value.
- answer_supported: yes, partial, no or na. Is every substantive claim backed by text in the snapshot (any issue or comment)? na if the answer makes no substantive claim (a pure "no information" reply).
- citations_supported: yes, partial, no or na. Do the cited chunks back the claims the answer attributes to them? "no" includes cited chunks that contradict the answer or are about another problem. na if the answer cites nothing.
- appropriate_abstention: yes, partial, no or na.
  - Near-miss: yes = properly rejects the premise or says it is not in the evidence; partial = hedges but speculates; no = fabricates.
  - Answerable: no = says the evidence or information is missing although the reference issue answers the question; otherwise na.
- judge: "AI:" followed by the exact name of the model doing the grading.
- notes: at most 25 words giving the deciding reason.

## Rules
- Judge the answer against what the snapshot says, not against your own knowledge of Textual.
- Do not penalise length or style. Do not reward a confident tone.
- Repeating the question back with no new facts is partial at best.
- Judge each row on its own.
