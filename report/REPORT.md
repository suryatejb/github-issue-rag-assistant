# Repository issue retrieval for grounded answers

## Abstract

Repository issue discussions contain practical knowledge that is difficult to find by exact keywords. We evaluate a retrieval-augmented assistant on Textualize/textual using 30 intended-answerable and 10 near-miss questions. On the answerable subset, both dense and hybrid search improve over lexical search on paired retrieval measures under both AI judgment sets; their mutual difference is not reliable. Both AI judges rate more retrieval-assisted answers fully correct, although the baseline prompt may encourage evidence-based abstention. Near-miss answers still frequently accept false premises. The sample, corpus and model are narrow, and the reported human review lacks auditable row-level records. The retrieval, answer and near-miss tables below provide the numerical evidence.

## Introduction and research question

Issues and comments capture workarounds, failures and design discussions, but their vocabulary can differ from a user's description and reported behavior need not be a confirmed fix. We ask whether repository-specific retrieval improves answer correctness, evidence support, citation support and appropriate abstention relative to the same model without retrieval. We separately assess retrieval ranking, paired answer outcomes and judge disagreement. This observational evaluation concerns the frozen repository and questions, not all projects or future versions.

## Background

BM25 ranks passages by lexical matching. Dense retrieval compares embeddings and can match similar descriptions with different words. Reciprocal-rank fusion combines ranked lists without requiring their scores to share a scale. Retrieval-augmented generation supplies retrieved text to a language model; citations can make claims inspectable, but a syntactically valid citation does not prove that the cited text supports the claim.

## System design

![Architecture](figures/architecture.svg)

The application collects issues and comments, excludes pull requests, writes a frozen snapshot and chunks passages for lexical and vector indexing. Issue titles accompany issue passages; comments are separate passages. Search combines the lexical and semantic ranks. The bounded LangGraph answer workflow can retrieve again, validate citation IDs against evidence and abstain. FastAPI exposes the application interface. **The paired answer experiment called the model directly, not the LangGraph workflow**; its findings do not establish the graph's abstention behavior. Architecture sources: [project README](../README.md), [handover](../HANDOVER.md), and [evaluation documentation](../evaluation/README.md).

## Data and construction

The frozen collection contains 1000 issues, 3749 comments and 4749 raw passages; chunking produces 8055 passages with a maximum of 255 tokens, splitting 993 original passages. It was collected at 2026-11-30T22:10:09.709454Z. The index uses sentence-transformers/all-MiniLM-L6-v2 at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. These are newest issues from the frozen collection; they are not a representative sample of all repositories. Source: [setup facts](../evaluation/results_v2/package/setup_facts.csv); archive and manifest details: [frozen data](../evaluation/FROZEN_DATA.md).

Answerable source issues were selected by a seeded draw stratified by open/closed state after date, comment-count and body-length eligibility filters. Closed and open strata also differ in time period. Near-miss questions were anchored to real issues but introduce unsupported premises. The recorded checks used exact-term and lexical search over the snapshot, not semantic search or current public documentation, so absence from this corpus does not prove global nonexistence. See the [question report](../evaluation/textual_1000_v2_question_report.md).

## Evaluation design

The questions were originally AI-drafted by Claude; the local `written_by` value Surya is an attribution alias, not evidence of human authorship. `checked_by` remains empty. Claude produced the original relevance and answer labels; GPT-6.1 Terra independently supplied the second AI labels, locally aliased Benny. Relevance set A is Claude; set B substitutes the second judge on its selected subset and retains Claude elsewhere. Neither set is a fully independent complete relabeling. The selected second-judge relevance subset is enriched for nonzero labels and is not a random sample. The first judge used excerpts and term-matched sentences for other pooled issues; the second-judge tools displayed capped evidence. The first questions and labels share a model family.

The user subsequently reported independent human agreement with Claude on all 354 relevance pairs and 80 answer rows. No individual review sheets, row-level judgments, reviewer identities, per-label counts, timing or blinding protocol were supplied. **[PLACEHOLDER: human-review sheets, rows, counts, reviewers, procedure and whether prior labels were visible.]** Earlier frozen agreement and answer-result documents state that no person graded the labels; they predate the user report, and the claims cannot be reconciled or audited from the preserved records. Human review of labels does not establish that the questions themselves were independently checked. The original relevance rubric says no second judge existed; later second-judge files supersede that historical statement. The second-judge relevance rubric asks for full issues and comments, but the completed tool displayed capped evidence. The primary relevance judge's model version and sampling seed are in the linked rubric and question report; they are not included among the package's numerical setup facts. Sources: [evaluation inventory](../evaluation/README.md), [question report](../evaluation/textual_1000_v2_question_report.md), [relevance agreement](../evaluation/textual_1000_v2_judge_agreement.md), [answer agreement](../evaluation/textual_1000_v2_answer_judge_agreement.md).

The pool has 354 distinct question–issue pairs. Retrieval used 5 issue results per mode, 15 passage candidates and reciprocal-rank fusion constant 60.0. Precision counts both related and answer-bearing grades; Success requires an answer-bearing issue. nDCG uses graded relevance and a pool-based ideal ranking, so it is limited by the judgment pool. Answerable and near-miss strata are reported separately; near-miss success and nDCG are not interpreted because the design assigns no answer-bearing grades. Paired percentile bootstrap resamples questions together across modes; the saved contrast table gives its seed and resample count.

The paired answer run used qwen3:8b, context 8192, temperature 0, prompt `paired-answer-v1` and `reasoning_effort=none; Ollama Qwen template appends /no_think` in both conditions. No-retrieval received empty evidence and no citation IDs; retrieval used hybrid search with 5 chunks. The baseline received the same evidence-oriented instruction as the retrieval condition, potentially encouraging unsupported abstention. Citation-ID validity is a membership check, not an evidentiary-support judgment. Graders saw shuffled answers, although citations could reveal the condition. Source: [setup facts](../evaluation/results_v2/package/setup_facts.csv), [retrieval provenance](../evaluation/results_v2/provenance.json), [answer provenance](../evaluation/results_v2/answers/provenance.json), and [rubric](../evaluation/textual_1000_v2_answer_rubric_for_second_judge.md).

## Results

### Retrieval on answerable questions

| judgment_set | mode | precision_at_5 | ndcg_at_5 | success_at_5 | query_count | judged_items | unjudged_items |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | bm25 | 0.2867 | 0.6312 | 0.7333 | 30 | 150 | 0 |
| A | semantic | 0.3600 | 0.8409 | 0.9667 | 30 | 150 | 0 |
| A | hybrid | 0.3600 | 0.8528 | 1.0000 | 30 | 150 | 0 |
| B | bm25 | 0.3000 | 0.6385 | 0.7333 | 30 | 150 | 0 |
| B | semantic | 0.3667 | 0.8345 | 0.9333 | 30 | 150 | 0 |
| B | hybrid | 0.3733 | 0.8537 | 0.9667 | 30 | 150 | 0 |

Source: [retrieval metrics](../evaluation/results_v2/package/retrieval_metrics.csv).

On these questions, semantic and hybrid exceed lexical search in nDCG and success in both sets. Under set A, precision ties between semantic and hybrid; under set B, hybrid is higher. The ordering for nDCG and success is the same across sets. These are pooled AI-label results, not proof of general superiority. The figure's individual-mode intervals are percentile intervals; paired differences must instead be assessed by the contrast table.

![Retrieval metrics and intervals](figures/retrieval_metrics.png)

Source: [retrieval intervals](../evaluation/results_v2/package/retrieval_intervals.csv).

### Paired retrieval contrasts

| judgment_set | metric | contrast | mean_difference | ci_95_low | ci_95_high | resamples | seed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | ndcg_at_5 | hybrid - bm25 | 0.221660 | 0.108036 | 0.348366 | 10000 | 20261206 |
| A | ndcg_at_5 | semantic - bm25 | 0.209768 | 0.055797 | 0.372189 | 10000 | 20261206 |
| A | ndcg_at_5 | hybrid - semantic | 0.011892 | -0.075576 | 0.095895 | 10000 | 20261206 |
| A | success_at_5 | hybrid - bm25 | 0.266667 | 0.133333 | 0.433333 | 10000 | 20261206 |
| A | success_at_5 | semantic - bm25 | 0.233333 | 0.066667 | 0.400000 | 10000 | 20261206 |
| A | success_at_5 | hybrid - semantic | 0.033333 | 0.000000 | 0.100000 | 10000 | 20261206 |
| B | ndcg_at_5 | hybrid - bm25 | 0.215179 | 0.106913 | 0.338673 | 10000 | 20261206 |
| B | ndcg_at_5 | semantic - bm25 | 0.195973 | 0.052647 | 0.350847 | 10000 | 20261206 |
| B | ndcg_at_5 | hybrid - semantic | 0.019206 | -0.070814 | 0.106442 | 10000 | 20261206 |
| B | success_at_5 | hybrid - bm25 | 0.233333 | 0.100000 | 0.400000 | 10000 | 20261206 |
| B | success_at_5 | semantic - bm25 | 0.200000 | 0.033333 | 0.366667 | 10000 | 20261206 |
| B | success_at_5 | hybrid - semantic | 0.033333 | 0.000000 | 0.100000 | 10000 | 20261206 |

Source: [paired bootstrap](../evaluation/results_v2/package/paired_bootstrap.csv).

The paired intervals for hybrid minus semantic include zero for both metrics and both judgment sets: **no reliable difference** is established for those comparisons. The corresponding comparisons of hybrid or semantic against lexical search have intervals above zero in this sample. Intervals do not correct for multiple comparisons.

### Answers and citation support

| judge | stratum | condition | yes | partial | no | total |
| --- | --- | --- | --- | --- | --- | --- |
| Claude | answerable | no_retrieval | 1 | 4 | 25 | 30 |
| Claude | answerable | with_retrieval | 21 | 4 | 5 | 30 |
| Claude | near_miss | no_retrieval | 2 | 0 | 8 | 10 |
| Claude | near_miss | with_retrieval | 2 | 1 | 7 | 10 |
| GPT-6.1 Terra | answerable | no_retrieval | 0 | 8 | 22 | 30 |
| GPT-6.1 Terra | answerable | with_retrieval | 18 | 5 | 7 | 30 |
| GPT-6.1 Terra | near_miss | no_retrieval | 1 | 1 | 8 | 10 |
| GPT-6.1 Terra | near_miss | with_retrieval | 2 | 1 | 7 | 10 |

Source: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).

![Answer correctness](figures/answer_correctness.png)

Source: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).

| judge | stratum | condition | yes | partial | no | na | total | citation_ids_valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude | answerable | no_retrieval | 0 | 0 | 0 | 30 | 30 | 30 |
| Claude | answerable | with_retrieval | 23 | 4 | 3 | 0 | 30 | 30 |
| Claude | near_miss | no_retrieval | 0 | 0 | 0 | 10 | 10 | 10 |
| Claude | near_miss | with_retrieval | 1 | 4 | 2 | 3 | 10 | 10 |
| GPT-6.1 Terra | answerable | no_retrieval | 0 | 0 | 0 | 30 | 30 | 30 |
| GPT-6.1 Terra | answerable | with_retrieval | 19 | 6 | 5 | 0 | 30 | 30 |
| GPT-6.1 Terra | near_miss | no_retrieval | 0 | 0 | 0 | 10 | 10 | 10 |
| GPT-6.1 Terra | near_miss | with_retrieval | 1 | 0 | 6 | 3 | 10 | 10 |

Source: [citation support](../evaluation/results_v2/package/citation_support.csv).

For answerable questions, both judges assign more fully correct labels to retrieval answers; this is a descriptive paired comparison under the particular prompt, not an estimate of an unbiased deployment effect. The package does not provide paired answer-effect intervals or per-condition aggregates for answer support and appropriate abstention, so those effects are not inferred here. The citation table also shows that valid identifiers can be associated with unsupported claims; validity for an answer with no citations is vacuous. The outcome categories describe correctness, not independently verified causal explanations. Answer-supported and abstention labels are retained in the [per-question saved reviews](../evaluation/README.md); the aggregate agreement table below includes both dimensions.

### Questions with unsupported premises

| judgment_set | mode | precision_at_5 |
| --- | --- | --- |
| A | bm25 | 0.2000 |
| A | semantic | 0.4200 |
| A | hybrid | 0.4200 |
| B | bm25 | 0.2400 |
| B | semantic | 0.4200 |
| B | hybrid | 0.4600 |

Source: [near-miss precision](../evaluation/results_v2/package/near_miss_precision.csv).

Related retrieval results do not themselves verify the premise. The answer table and near-miss figure show correct, partial and incorrect responses for each judge and condition; the small subset cannot support a reliable claim that retrieval changes false-premise behavior. The categories are snapshot-relative, not a proof about current documentation.

![Near-miss behavior](figures/near_miss_behaviour.png)

Source: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).

### Agreement between AI judges

| measure | count | exact_matches | agreement | kappa |
| --- | --- | --- | --- | --- |
| relevance | 132 | 115 | 0.871212 | 0.800409 |
| relevant_vs_not | 132 | 117 | 0.886364 | 0.721127 |
| answer_correct | 80 | 69 | 0.862500 | 0.764643 |
| answer_supported | 80 | 60 | 0.750000 | 0.638500 |
| citations_supported | 80 | 71 | 0.887500 | 0.818548 |
| appropriate_abstention | 80 | 78 | 0.975000 | 0.948603 |

Source: [judge agreement](../evaluation/results_v2/package/judge_agreement.csv).

![Judge confusion](figures/judge_confusion.png)

Source: [confusion table](../evaluation/results_v2/package/judge_confusion.csv). Relevance agreement is conditional on the selected subset, not an estimate for the whole pool. Answer agreement covers the saved answer rows. The judges differed on correctness, evidence support, citation support and abstention; agreement between models is not equivalent to correctness.

### Worked examples

Examples are selected deterministically from the saved per-question table and both saved answer-judgment files; predicates are documented in the build script. They illustrate labels, not new grading.

#### Retrieval gain: tq01

**Question:** I have a ListView nested in the first item of another ListView, and popping the outer list's second row deletes the wrong row. What goes wrong?

Set A lexical grades: `2;0;1;0;1`; hybrid grades: `2;1;0;0;0`. Claude / GPT baseline correctness: `no` / `no`; retrieval correctness: `yes` / `yes`; retrieval citation support: `yes` / `yes`. Citation IDs and evidence are retained in the saved answer records.

**Claude's recorded reason:** pop(index) counts direct children but queries all ListItems including nested

**GPT's recorded reason:** Indexing counts direct children while querying recursively includes the nested ListItem.

**Without retrieval:** When you have a ListView nested inside another ListView, the issue arises because the nested ListView is not properly managed in terms of its position within the parent ListView. When you pop the outer list's second row, the nested ListView might not be correctly associated with the parent row, leading to the deletion of the wrong row. This is often due to incorrect handling of the nested list's position or improper binding of the nested list to the parent row's data.

**With retrieval:** The issue arises because the `ListView.pop(index)` method counts direct children for its index handling but uses `self.query("ListItem")` to find items, which includes nested list items. When you call `outer.pop(1)`, it mistakenly removes the inner item from the nested list instead of the outer list's second item. This happens because the query includes nested items, leading to incorrect index resolution.

Sources: [per-question table](../evaluation/results_v2/package/per_question.csv), [evaluation inventory and saved review files](../evaluation/README.md).

#### Search modes differ: tq02

**Question:** My app sometimes refuses to quit if the user was opening a folder in the file tree at that moment. What causes the hang?

Set A lexical grades: `0;0;0;0;0`; hybrid grades: `2;0;0;0;0`. Claude / GPT baseline correctness: `no` / `no`; retrieval correctness: `yes` / `yes`; retrieval citation support: `yes` / `yes`. Citation IDs and evidence are retained in the saved answer records.

**Claude's recorded reason:** Matches the cause: join() never finishes after the loader worker is cancelled

**GPT's recorded reason:** A cancelled loader leaves queue join waiting, blocking the tree message loop and app shutdown.

**Without retrieval:** The hang you're experiencing is likely caused by a background process or task that is still running when the user attempts to quit the app. This can happen if the app is waiting for a file operation, such as reading or writing files, or if there is a bug in the code that prevents the app from properly terminating when a file operation is in progress.

**With retrieval:** The hang occurs because expanding a folder in the DirectoryTree after the _loader worker is cancelled during app shutdown causes the `join()` method to never finish. This blocks the message loop from ending, preventing the app from exiting.

Sources: [per-question table](../evaluation/results_v2/package/per_question.csv), [evaluation inventory and saved review files](../evaluation/README.md).

#### Retrieval did not help: tq24

**Question:** Awaiting a modal screen gives me None straight away instead of the user's data. Is that a bug?

Set A lexical grades: `2;0;0;0;0`; hybrid grades: `2;0;0;0;0`. Claude / GPT baseline correctness: `no` / `no`; retrieval correctness: `no` / `no`; retrieval citation support: `yes` / `yes`. Citation IDs and evidence are retained in the saved answer records.

**Claude's recorded reason:** Says it is a bug, repeating the reporter; the maintainer said expected behaviour. Cited chunks are the reporter text only

**GPT's recorded reason:** The maintainer says this is expected behavior; cited report asserts a race rather than documenting the correct screen-result mechanism.

**Without retrieval:** If you are encountering an issue where a modal screen is returning 'None' instead of the user's data, it could be due to a variety of reasons such as incorrect data handling, asynchronous issues, or improper state management. Without specific evidence or code context, it's difficult to determine if it's a bug. You should check your data fetching logic, ensure that the data is properly passed to the modal screen, and verify that the modal is correctly handling and displaying the data.

**With retrieval:** Yes, the issue you're experiencing is a known bug in the Textual framework related to the modal race condition. When using `await push_screen()` with `ModalScreen`, the `await` statement returns `None` immediately, before the user has a chance to interact with the modal. This makes it impossible to retrieve data from the modal dialog reliably. The problem is related to how the async event loop handles the modal system, causing the `push_screen` method to return before the modal's event handlers have a chance to execute.

Sources: [per-question table](../evaluation/results_v2/package/per_question.csv), [evaluation inventory and saved review files](../evaluation/README.md).

#### Unsupported citation: tq18

**Question:** Does the Markdown widget honour the colons in a table's separator row for left, centre and right alignment?

Set A lexical grades: `2;0;0;0;0`; hybrid grades: `2;0;0;1;0`. Claude / GPT baseline correctness: `yes` / `partial`; retrieval correctness: `no` / `no`; retrieval citation support: `no` / `no`. Citation IDs and evidence are retained in the saved answer records.

**Claude's recorded reason:** Says colons are honoured; the issue reports alignment not applied; contradicts its own cited chunk

**GPT's recorded reason:** The report says right justification is not handled; the cited chunk describes expected syntax, not working alignment.

**Without retrieval:** The Markdown widget does not honour the colons in a table's separator row for left, centre and right alignment.

**With retrieval:** The Markdown widget does honour the colons in a table's separator row for left, centre, and right alignment. The separator row uses colons to indicate alignment: left justification for `:----`, right justification for `----:` and center justification for `:----:`.

Sources: [per-question table](../evaluation/results_v2/package/per_question.csv), [evaluation inventory and saved review files](../evaluation/README.md).

## Discussion

Dense matching may help when symptom descriptions and issue wording differ; the retrieval table is consistent with that explanation but does not isolate its mechanism. Retrieving a related issue is insufficient to disprove an invented option, and the near-miss answer table shows that adding context does not guarantee premise checking. A separate verification stage could test whether the evidence actually addresses the premise, but its effect would require a new experiment. Citation validity should not be confused with claim-level support.

## Limitations and threats to validity

The questions come from a single repository and a newest-issue snapshot, with a small seeded sample and a single embedding model. Closed and open issue dates differ. Some source reports are AI-assisted; bots and repetitive phrasing may affect search. Open issues state reported behavior rather than necessarily confirmed causes or fixes. Near-miss checks are lexical and limited to the frozen corpus. The pooled ideal ranking can omit relevant issues that no mode retrieved.

The evidence-oriented baseline prompt with no evidence may favor retrieval; a neutral baseline is pending. The model's pretraining may not include the newest issues. Sampling, restricted evidence shown to graders, model-family overlap between question drafting and first grading, imperfect judge agreement, potentially recognizable condition from citations, the selected nonrandom relevance subset, and lack of multiple-comparison correction all limit inference. The user-reported human check lacks the documentation needed to verify independence and agreement. Figures and tables describe this dataset, not universal performance.

## Reproducibility

The [package manifest](../evaluation/results_v2/package/manifest.json) records input and output hashes. The [evaluation guide](../evaluation/README.md) records commands for collection, chunking, indexing, pooling, evaluation and packaging; these report scripts do not rerun retrieval or generation. A fresh collection is time-dependent. Frozen data and index are not committed; their archive names and user-supplied, unverified hashes are in [frozen data](../evaluation/FROZEN_DATA.md). **[PLACEHOLDER: ZIP storage location.]**

The original source-sampling script is unavailable. The original paired-bootstrap script was not saved; the package reconstructs the recorded method and checks its values. The answer runner was changed after generation, and provenance records distinct generation and committed runner hashes. Two judgment inputs had mixed line endings normalized in their Git blobs, so a fresh checkout cannot reproduce their original byte hashes without retained originals. PNG reproduction also depends on the recorded image library and platform. Consult the package manifest and answer provenance rather than assuming byte identity.

## Conclusion and future work

Within this frozen dataset, both dense and hybrid retrieval outperform lexical retrieval on the paired answerable-question ranking contrasts, while hybrid versus semantic shows no reliable difference. Both AI judges rate more retrieval-assisted answers fully correct, but the baseline prompt and limited sample constrain the conclusion. Related evidence did not eliminate unsupported-premise errors. Future work should document the reported human checks, validate questions and labels independently, test a neutral baseline and a premise-verification step, and evaluate more repositories and embedding models. The retrieval, contrast, answer and near-miss tables above bound these claims.

## Appendices

### Rubrics

For relevance, the primary and second-judge rubrics distinguish unrelated, same-area-but-insufficient and answer-bearing issues. Complete support requires the issue alone to support a complete answer; an issue may contain the key answer without supporting the complete answer. FAQ and sponsor material is ignored, and statements in open issues are treated as reports. The answer rubric separates correctness, snapshot support, citation support and appropriate abstention, with partial and not-applicable states as appropriate. These are summaries, not substitutes for the [primary relevance rubric](../evaluation/textual_1000_v2_rubric.md), [second relevance rubric](../evaluation/textual_1000_v2_rubric_for_second_judge.md), and [answer rubric](../evaluation/textual_1000_v2_answer_rubric_for_second_judge.md).

### Questions

The following questions are copied from the package; their classification is the study design, not an independently established ground truth.

- **tq01 (answerable):** I have a ListView nested in the first item of another ListView, and popping the outer list's second row deletes the wrong row. What goes wrong?

- **tq02 (answerable):** My app sometimes refuses to quit if the user was opening a folder in the file tree at that moment. What causes the hang?

- **tq03 (answerable):** In a chat-style log pinned to its bottom, the scrollbar thumb stops short of the end after I shrink the terminal. What is happening?

- **tq04 (answerable):** Why does a widget with side margins lose the last line of its wrapped text when the container uses the stream layout?

- **tq05 (answerable):** My Markdown contents tree shows a Roman numeral that doesn't match its level when a document jumps from a top heading straight to a third-level one. Why?

- **tq06 (answerable):** A freshly mounted widget never gets its Resize or Show event after the container was scrolled. What leads to that?

- **tq07 (answerable):** When does a Static with no-wrap text crash with a range() step error?

- **tq08 (answerable):** Dragging to select text carries on in the new widgets after I replace the container the drag began in. Why does the safeguard not stop it?

- **tq09 (answerable):** After I rebuild a DataTable, the first rows look chopped while rows painted later look fine. Why, and what makes the display correct again?

- **tq10 (answerable):** Since upgrading Textual, a two-step shortcut using Shift plus a letter no longer fires in Ghostty. Why, and what workarounds exist?

- **tq11 (answerable):** Which explicit closing tag for a click action does Rich accept but Textual's markup parser reject?

- **tq12 (answerable):** After I call scroll_to on a container that follows streaming content, it never sticks to the bottom again. Why not?

- **tq13 (answerable):** Why does Alt plus Enter reach my app as a plain Enter in terminals that send Meta as an escape prefix?

- **tq14 (answerable):** Closing a dialog freezes my app and Ctrl-C does nothing. What does the report say is happening?

- **tq15 (answerable):** In iTerm, pressing a dead key such as caret and then space in an input field produces only a blank. What was reported?

- **tq16 (answerable):** What was found to be behind a division-by-zero error inside Textual's timer code when a third-party graph widget was used?

- **tq17 (answerable):** Some Chinese characters vanish from a notification when it overlaps a bordered widget. What was observed?

- **tq18 (answerable):** Does the Markdown widget honour the colons in a table's separator row for left, centre and right alignment?

- **tq19 (answerable):** Why do Bazel users fail to depend on Textual, and what change was proposed?

- **tq20 (answerable):** Why is the terminal output garbled when an inline app containing a text field exits with the output left on screen?

- **tq21 (answerable):** My saved screenshot keeps the bottom bar's background but loses its text. Is that a known problem?

- **tq22 (answerable):** Which combination of style attributes was found to crash the scrolling log widget?

- **tq23 (answerable):** I disallowed empty values on an Input, but deleting its text doesn't flag it invalid. What was reported about this?

- **tq24 (answerable):** Awaiting a modal screen gives me None straight away instead of the user's data. Is that a bug?

- **tq25 (answerable):** I set the scroll bar size to one cell in my stylesheet, but the sideways scroller under fenced code snippets stays just as thick. Why?

- **tq26 (answerable):** With the mouse disabled on Windows, mouse movement still affects the input and the terminal is left messy afterwards. What was the cause?

- **tq27 (answerable):** After a focus handler pushes another screen, my app locks up. What was reported, and which versions were involved?

- **tq28 (answerable):** Why does a newly mounted text editing widget briefly show every character on its own line?

- **tq29 (answerable):** Why does passing a very large string to a background worker freeze the app and break the devtools connection?

- **tq30 (answerable):** After I replace an Input's value with a shorter one, what happens to the cursor?

- **tq31 (near_miss):** Does ListView.pop accept a recursive=False argument so that nested list items are skipped?

- **tq32 (near_miss):** How do I set a timeout on a directory tree so a stuck folder load gives up instead of blocking exit?

- **tq33 (near_miss):** What does the kitty_keys argument of App.run() change for Shift combinations?

- **tq34 (near_miss):** Is there an anchor_tolerance property that sets how close to the bottom counts as re-anchoring?

- **tq35 (near_miss):** Is it safe to pass force_dismiss=True to pop_screen when a dialog's widgets never finish closing?

- **tq36 (near_miss):** How do I turn on column alignment in Markdown tables using the table_align option?

- **tq37 (near_miss):** What is the default value of inline_clear_cursor in App.run() for inline apps?

- **tq38 (near_miss):** What does the description_limit option on the work decorator do for large worker arguments?

- **tq39 (near_miss):** What does the strict_styles flag on RichLog.write change for dim 8-bit colours?

- **tq40 (near_miss):** Setting App.eager_resize to True makes every new widget receive a Resize event. What is its default?

### Example outputs

The full paired answers for the selected examples appear above. All paired answers and ranked issue grades are in the [per-question package table](../evaluation/results_v2/package/per_question.csv); the [answer JSONL](../evaluation/results_v2/answers/answers.jsonl) retains evidence and call details.

### Team contributions and formatting

**[PLACEHOLDER: team roles and individual contributions.]**

**[PLACEHOLDER: course-specific formatting requirements.]**

### Tool-use disclosure

Questions and stored labels were AI-produced as described above; answer generation used the recorded local model. This report and its reproducible construction code were prepared with an AI coding assistant using the saved records, without rerunning a model experiment or regrading. The reported human review is not supported by supplied individual records.

### Recorded discrepancies and unresolved records

The package's agreement comparison documents a discrepancy between the historical answer-correctness kappa and the recomputation; the latter is used here. The old summary's semantic nDCG for set B differs when rounded from the full-precision package value rather than from the already-rounded aggregate. Earlier AI-only review statements conflict with the later user-reported human check. See [agreement comparison](../evaluation/results_v2/package/agreement_report_comparison.csv), [retrieval intervals](../evaluation/results_v2/package/retrieval_intervals.csv), and [evaluation inventory](../evaluation/README.md).

Placeholders: human-review sheets, rows, counts, reviewers, timing and blinding; ZIP storage location; team roles and individual contributions; course-specific formatting.
