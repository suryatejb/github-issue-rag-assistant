# Demo specification (for the coding agent)

## Goal
A friendly 10-minute demo of the GitHub Issue RAG Assistant for a non-expert friend. It must be reliable and offline, show real saved results, and tell an honest story: the model alone fails on recent issues, retrieval fixes that, semantic and hybrid search beat keyword search, and retrieval alone does not catch false premises.

## Hard rules
- Do not modify, rename or regenerate any existing data, snapshot, index, question, pool, judgment, provenance or results file. Read them only.
- Do not run any LLM, do any new grading, or change any result. Retrieval (search) may be re-run only to obtain the top five issues per mode, using the settings in evaluation/textual_1000_v2_provenance.json; cross-check the grades against evaluation/results_v2/per_question_results.csv and stop if they differ.
- No network at demo time and no external CDN, font or script. One self-contained HTML file.
- Every number on the page must come from the results package (evaluation/results_v2/package/) or the files listed below. Add a test comparing the numbers in the generated page with the sources.
- Every statement about how questions, labels and grades were produced or checked must be taken from the repository's records (evaluation/README.md, provenance files, rubric and agreement files, question report, report/REPORT.md). Do not omit anything they say and do not add claims they do not make. If records conflict, report the conflict.

## Inputs (read-only)
- evaluation/textual_1000_v2_queries.jsonl (40 questions)
- evaluation/textual_1000_v2_pool.csv and both judgment files (sets A and B)
- evaluation/results_v2/package/* (tables, figures, results.md) and evaluation/results_v2/*.csv
- evaluation/results_v2/answers/answers.jsonl, review.csv, review_key.csv, and the answer grade files
- report/REPORT.md and report/figures/ (reuse figures and wording so the demo matches the report)
- the frozen chunked snapshot and index referenced in evaluation/FROZEN_DATA.md
- existing code to reuse: scripts/render_comparison.py, app/main.py, app/search.py

## Deliverables
scripts/build_demo.py generating demo/index.html; demo/README.md (rebuild, open, present); demo/TALK_TRACK.md (10-minute running order, one paragraph per segment, with the exact question to show in each); demo/CHECKLIST.md (warm up the model, start commands, backup recording steps, fallback if the model is slow). Tests. Commit.

## Page sections
1. Title and the question: "Can an AI answer questions about a project's GitHub issues?" A one-line caveat on every view, generated from the repository's provenance records (number of questions, repository, how labels were produced and checked).
2. Scoreboard: charts as inline SVG or plain JS (no libraries): retrieval metrics for BM25, semantic and hybrid; answer correctness with and without retrieval; behaviour on questions about things that do not exist. Toggle between the two judgment sets. A plain-language caption under each chart.
3. Question browser: all 40 questions (filter: all, answerable, about-nonexistent). Selecting one shows side by side: the model alone, the model with retrieval (answer and citation IDs, each expandable to the cited chunk), and three columns for BM25, semantic and hybrid with the top five issue cards (number, title, state, link) coloured by relevance grade (2 green, 1 amber, 0 grey).
4. Featured stories in this order, selected by script and verified against the data: (a) a clear gain from retrieval (tq10 if it qualifies); (b) a question where BM25's top five has no grade-2 issue and hybrid's does; (c) a question about something that does not exist where the answer accepts the false premise (tq38 or tq35); (d) optional: a case where a cited chunk contradicts the answer (tq18 if it qualifies).
5. "How we know" and limitations panels: take their content from the report's methods and limitations sections, shortened, without dropping any caveat the report states.
6. "Try it live": how to start the existing FastAPI app and the Ollama model used in the experiment, and a fallback that uses the saved answers.

## Style
Large readable type for a projector, light and dark schemes, keyboard navigation, no animation that delays content.

## Acceptance checklist
- Opens by double-click and works with the network off.
- Scoreboard numbers equal the results package for both judgment sets.
- All 40 questions browsable; top-five grades equal per_question_results.csv.
- Each featured story exists and is checked by the script.
- Existing tests unchanged and passing; new tests pass; hashes of all input files unchanged after the build.
Report: files added, commit id, test results, and anything that could not be shown.
