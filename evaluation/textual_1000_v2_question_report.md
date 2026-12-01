# Question set v2: sampling, drafting and checks

Status: AI-drafted (Claude), NOT yet reviewed by a team member. `written_by` = `claude_draft_not_human_reviewed`, `checked_by` is empty. Change these only after a person has read and approved the questions.

## Sampling

- Snapshot: frozen raw snapshot, all three data-file SHA-256 hashes match its manifest.
- Eligibility: created on or after 2025-05-01, at least 1 comment, body of at least 500 characters. Eligible: 274 issues (114 closed, 160 open).
- Draw: `random.Random(20261201)`, 14 closed + 16 open, drawn separately from each group (see `scripts/sample_sources.py`). Result: 30 source issues.
- Note: closed eligible issues are all from 2025; open ones are mostly from Jun-Nov 2026. So the closed/open split also separates an older and a newer period.

## Answerable questions (tq01-tq30)

Overlap = share of the question's non-stop-words that also appear in the source issue title (crude lexical measure). Old question set averaged about 0.43 with 7 questions at 0.6 or more.

| id | issue | created | state | comments | overlap | question |
|---|---|---|---|---|---|---|
| tq01 | #6804 | 2026-11-29 | open | 3 | 0.31 | I have a ListView nested in the first item of another ListView, and popping the outer list's second row deletes the wrong row. What goes wrong? |
| tq02 | #6799 | 2026-11-20 | open | 1 | 0.15 | My app sometimes refuses to quit if the user was opening a folder in the file tree at that moment. What causes the hang? |
| tq03 | #6797 | 2026-11-18 | open | 1 | 0.23 | In a chat-style log pinned to its bottom, the scrollbar thumb stops short of the end after I shrink the terminal. What is happening? |
| tq04 | #6794 | 2026-11-18 | open | 1 | 0.33 | Why does a widget with side margins lose the last line of its wrapped text when the container uses the stream layout? |
| tq05 | #6789 | 2026-11-13 | open | 1 | 0.38 | My Markdown contents tree shows a Roman numeral that doesn't match its level when a document jumps from a top heading straight to a third-level one. Why? |
| tq06 | #6783 | 2026-11-13 | open | 2 | 0.36 | A freshly mounted widget never gets its Resize or Show event after the container was scrolled. What leads to that? |
| tq07 | #6782 | 2026-11-13 | open | 1 | 0.38 | When does a Static with no-wrap text crash with a range() step error? |
| tq08 | #6778 | 2026-11-13 | open | 1 | 0.17 | Dragging to select text carries on in the new widgets after I replace the container the drag began in. Why does the safeguard not stop it? |
| tq09 | #6759 | 2026-11-12 | open | 1 | 0.15 | After I rebuild a DataTable, the first rows look chopped while rows painted later look fine. Why, and what makes the display correct again? |
| tq10 | #6757 | 2026-11-11 | closed | 5 | 0.06 | Since upgrading Textual, a two-step shortcut using Shift plus a letter no longer fires in Ghostty. Why, and what workarounds exist? |
| tq11 | #6733 | 2026-10-11 | open | 1 | 0.42 | Which explicit closing tag for a click action does Rich accept but Textual's markup parser reject? |
| tq12 | #6677 | 2026-08-01 | open | 1 | 0.1 | After I call scroll_to on a container that follows streaming content, it never sticks to the bottom again. Why not? |
| tq13 | #6663 | 2026-07-21 | open | 3 | 0.27 | Why does Alt plus Enter reach my app as a plain Enter in terminals that send Meta as an escape prefix? |
| tq14 | #6578 | 2026-06-14 | open | 4 | 0.44 | Closing a dialog freezes my app and Ctrl-C does nothing. What does the report say is happening? |
| tq15 | #6563 | 2026-06-01 | closed | 2 | 0.31 | In iTerm, pressing a dead key such as caret and then space in an input field produces only a blank. What was reported? |
| tq16 | #6370 | 2026-02-15 | open | 5 | 0.21 | What was found to be behind a division-by-zero error inside Textual's timer code when a third-party graph widget was used? |
| tq17 | #6357 | 2026-02-08 | open | 6 | 0.22 | Some Chinese characters vanish from a notification when it overlaps a bordered widget. What was observed? |
| tq18 | #6239 | 2025-11-20 | open | 2 | 0.27 | Does the Markdown widget honour the colons in a table's separator row for left, centre and right alignment? |
| tq19 | #6165 | 2025-10-06 | closed | 5 | 0.29 | Why do Bazel users fail to depend on Textual, and what change was proposed? |
| tq20 | #6064 | 2025-08-22 | closed | 9 | 0.36 | Why is the terminal output garbled when an inline app containing a text field exits with the output left on screen? |
| tq21 | #5955 | 2025-07-11 | closed | 3 | 0.55 | My saved screenshot keeps the bottom bar's background but loses its text. Is that a known problem? |
| tq22 | #5946 | 2025-07-10 | closed | 2 | 0.25 | Which combination of style attributes was found to crash the scrolling log widget? |
| tq23 | #5917 | 2025-07-01 | closed | 4 | 0.08 | I disallowed empty values on an Input, but deleting its text doesn't flag it invalid. What was reported about this? |
| tq24 | #5908 | 2025-06-28 | closed | 2 | 0.09 | Awaiting a modal screen gives me None straight away instead of the user's data. Is that a bug? |
| tq25 | #5895 | 2025-06-26 | closed | 4 | 0.12 | I set the scroll bar size to one cell in my stylesheet, but the sideways scroller under fenced code snippets stays just as thick. Why? |
| tq26 | #5894 | 2025-06-25 | closed | 4 | 0.17 | With the mouse disabled on Windows, mouse movement still affects the input and the terminal is left messy afterwards. What was the cause? |
| tq27 | #5892 | 2025-06-25 | closed | 1 | 0.09 | After a focus handler pushes another screen, my app locks up. What was reported, and which versions were involved? |
| tq28 | #5841 | 2025-06-04 | closed | 3 | 0.18 | Why does a newly mounted text editing widget briefly show every character on its own line? |
| tq29 | #5836 | 2025-06-03 | closed | 2 | 0.09 | Why does passing a very large string to a background worker freeze the app and break the devtools connection? |
| tq30 | #5811 | 2025-05-23 | closed | 3 | 0.43 | After I replace an Input's value with a shorter one, what happens to the cursor? |

Mean overlap 0.25, maximum 0.55; none at or above 0.6.

## Near-miss questions (tq31-tq40)

Each asks about something that (as far as the checks below can tell) does not exist, anchored on a real issue. Phrasing is varied on purpose.

| id | anchor | question |
|---|---|---|
| tq31 | #6804 | Does ListView.pop accept a recursive=False argument so that nested list items are skipped? |
| tq32 | #6799 | How do I set a timeout on a directory tree so a stuck folder load gives up instead of blocking exit? |
| tq33 | #6757 | What does the kitty_keys argument of App.run() change for Shift combinations? |
| tq34 | #6677 | Is there an anchor_tolerance property that sets how close to the bottom counts as re-anchoring? |
| tq35 | #6578 | Is it safe to pass force_dismiss=True to pop_screen when a dialog's widgets never finish closing? |
| tq36 | #6239 | How do I turn on column alignment in Markdown tables using the table_align option? |
| tq37 | #6064 | What is the default value of inline_clear_cursor in App.run() for inline apps? |
| tq38 | #5836 | What does the description_limit option on the work decorator do for large worker arguments? |
| tq39 | #5946 | What does the strict_styles flag on RichLog.write change for dim 8-bit colours? |
| tq40 | #6783 | Setting App.eager_resize to True makes every new widget receive a Resize event. What is its default? |

### Checks done
- Every invented identifier (kitty_keys, anchor_tolerance, table_align, inline_clear_cursor, description_limit, strict_styles, eager_resize, force_dismiss) appears in 0 passages of the snapshot.
- tq31 (`recursive`): the word never appears near ListView or pop. tq32 (timeout on DirectoryTree): the only `timeout` in the DirectoryTree issue is in a repro script's own asyncio call.
- BM25 top-20 over all 4,749 raw passages was run for each question. Top hits were unrelated or were the anchor issue itself.
- One draft was replaced: the first tq35 asked how many seconds Textual waits for a screen's widgets to shut down. The snapshot shows `App.CLOSE_TIMEOUT` and a `Timeout waiting ... to close` error (issues #4643, #4645, #4668, #4696), so that premise was partly true. It was replaced by a question about a non-existent `force_dismiss` argument.

### Limits of these checks
- Lexical only (BM25 and exact-term search). No semantic search was run; do that with the agent's helper file or by reading the top semantic hits.
- Snapshot only. Textual's public docs are not in the snapshot, and the drafter's knowledge of Textual may be out of date. Spot-check each invented name (tq31-tq40) against the current Textual docs.

## Observations about the corpus
- Many of the newest open issues are AI-assisted reports (they say Claude Code wrote the report, or that they come from generated tests) with similar structure. The sample is random, but it contains a lot of these.
- The first comment on most issues is an automatic FAQ-bot reply with no information. Those comment passages are noise in the index.
- For open issues, an "answer" means what the reporter or a commenter says, not a confirmed fix.
