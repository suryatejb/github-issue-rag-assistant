"""Build a report from preserved experiment results without running experiments."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "evaluation" / "results_v2" / "package"
REPORT = ROOT / "report"
NUMBER = re.compile(r"(?<!\d)(?:[+-](?<![A-Za-z0-9][+-]))?\d+(?:\.\d+)?")
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "first": "1", "second": "2", "third": "3",
    "fourth": "4", "fifth": "5", "single": "1", "both": "2",
}
WORD_NUMBER = re.compile(r"\b(?:" + "|".join(NUMBER_WORDS) + r")\b", re.IGNORECASE)


def extract_numbers(text: str) -> list[str]:
    return NUMBER.findall(text) + WORD_NUMBER.findall(text)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def table(rows: list[dict[str, str]], columns: list[str]) -> str:
    def escape(value: str) -> str:
        return value.replace("|", r"\|").replace("\n", " ")

    return "\n".join(
        ["| " + " | ".join(columns) + " |",
         "| " + " | ".join("---" for _ in columns) + " |"]
        + ["| " + " | ".join(escape(row[column]) for column in columns) + " |"
           for row in rows]
    )


def package(name: str) -> Path:
    return PACKAGE / name


def verify_package() -> None:
    manifest = json.loads(package("manifest.json").read_text(encoding="utf-8"))
    for path, digest in manifest["outputs_sha256"].items():
        actual = hashlib.sha256(package(path).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Package output hash mismatch: {path}")
    for path, digest in manifest["inputs_sha256"].items():
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Package input hash mismatch: {path}")


def select_examples() -> list[tuple[str, dict[str, str], dict[str, str], dict[str, str]]]:
    questions = read_csv(package("per_question.csv"))
    key = {r["review_id"]: r["condition"] for r in read_csv(
        ROOT / "evaluation" / "results_v2" / "answers" / "review_key.csv")}
    first = read_csv(ROOT / "evaluation" / "textual_1000_v2_answer_review_claude_filled.csv")
    second = [r for part in range(1, 5) for r in read_csv(
        ROOT / "evaluation" / f"judge2_answers_part{part}.csv")]
    answer_file = ROOT / "evaluation" / "results_v2" / "answers" / "answers.jsonl"
    answers = [json.loads(line) for line in answer_file.read_text(encoding="utf-8").splitlines()]
    saved_answers = {(r["query_id"], r["condition"]): r for r in answers}
    if len(saved_answers) != len(answers):
        raise ValueError("Duplicate saved answers")
    grades = []
    for rows in (first, second):
        mapped = {(r["query_id"], key[r["review_id"]]): r for r in rows}
        if len(mapped) != len(rows):
            raise ValueError("Duplicate answer judgments")
        grades.append(mapped)
    chosen = []
    used: set[str] = set()
    for kind in ("retrieval gain", "search modes differ", "retrieval did not help",
                 "unsupported citation"):
        for q in questions:
            query = q["query_id"]
            if query in used:
                continue
            a, b = grades
            n, w = "no_retrieval", "with_retrieval"
            for data in grades:
                for condition in (n, w):
                    if data[query, condition]["answer"] != q[condition + "_answer"]:
                        raise ValueError(f"Answer mismatch for {query} / {condition}")
            if kind == "retrieval gain":
                match = q["stratum"] == "answerable" and all(
                    d[query, n]["answer_correct"] != "yes"
                    and d[query, w]["answer_correct"] == "yes" for d in grades)
            elif kind == "search modes differ":
                match = q["stratum"] == "answerable" and (
                    ("2" in q["A_bm25_grades"].split(";"))
                    != ("2" in q["A_hybrid_grades"].split(";")))
            elif kind == "retrieval did not help":
                match = all(d[query, n]["answer_correct"] == "no"
                            and d[query, w]["answer_correct"] == "no" for d in grades)
            else:
                match = all(d[query, w]["citations_supported"] == "no" for d in grades)
                match = match and all(d[query, w]["citation_ids_valid"] == "true"
                                      and json.loads(d[query, w]["citation_ids"])
                                      for d in grades)
                if match:
                    saved = saved_answers[query, w]
                    cited = set(saved["citation_ids"])
                    evidence = {item["passage_id"] for item in saved["retrieved_evidence"]}
                    match = (bool(cited) and cited <= evidence
                             and all(set(json.loads(d[query, w]["citation_ids"])) == cited
                                     for d in grades))
            if match:
                chosen.append((kind, q,
                               {**a[query, w], "baseline_correct": a[query, n]["answer_correct"]},
                               {**b[query, w], "baseline_correct": b[query, n]["answer_correct"]}))
                used.add(query)
                break
        else:
            raise ValueError(f"No qualifying example: {kind}")
    return chosen


def build() -> tuple[str, int]:
    verify_package()
    pieces: list[str] = []
    numeric_count = 0

    def add(text: str, *sources: Path) -> None:
        nonlocal numeric_count
        # A block's numeric tokens must appear in its declared sources or source paths.
        # Full regeneration additionally detects changed or inserted numbers in context.
        numeric_sources = [p for p in sources if p.parent == PACKAGE
                           or p.name.endswith("provenance.json")
                           or p.name == "manifest.json"]
        available = "\n".join(str(p.relative_to(ROOT)) + "\n"
                              + p.read_text(encoding="utf-8-sig")
                              for p in numeric_sources)
        allowed = set(NUMBER.findall(available))
        nums = NUMBER.findall(text)
        words = WORD_NUMBER.findall(text)
        # A word is supported by its occurrence in the source or by an explicit
        # numeric equivalent there. Compound number words are not used in prose.
        source_words = {word.lower() for word in WORD_NUMBER.findall(available)}
        integers = {str(int(float(n))) for n in allowed
                    if float(n).is_integer() and abs(float(n)) < 1e15}
        missing = [n for n in nums if n not in allowed]
        missing.extend(word for word in words if word.lower() not in source_words
                       and NUMBER_WORDS[word.lower()] not in integers)
        if missing:
            raise ValueError(f"Unmapped numeric tokens {missing} in: {text[:160]}")
        numeric_count += len(nums) + len(words)
        pieces.append(text.strip())

    setup = {r["fact"]: r["value"] for r in read_csv(package("setup_facts.csv"))}
    facts = package("setup_facts.csv")
    metrics = package("retrieval_metrics.csv")
    bootstrap = package("paired_bootstrap.csv")
    outcomes = package("answer_outcomes.csv")
    citation = package("citation_support.csv")
    agreement = package("judge_agreement.csv")
    near = package("near_miss_precision.csv")
    questions = package("per_question.csv")
    provenance = ROOT / "evaluation" / "results_v2" / "provenance.json"
    answer_provenance = ROOT / "evaluation" / "results_v2" / "answers" / "provenance.json"
    answer_count = json.loads(answer_provenance.read_text(encoding="utf-8"))["validation"]["answer_count"]
    history = ROOT / "evaluation" / "README.md"
    question_report = ROOT / "evaluation" / "textual_1000_v2_question_report.md"
    rubric = ROOT / "evaluation" / "textual_1000_v2_rubric.md"
    rubric2 = ROOT / "evaluation" / "textual_1000_v2_answer_rubric_for_second_judge.md"
    judge_history = ROOT / "evaluation" / "textual_1000_v2_judge_agreement.md"
    answer_history = ROOT / "evaluation" / "textual_1000_v2_answer_judge_agreement.md"
    add("# Repository issue retrieval for grounded answers", facts)
    add(f"""## Abstract

Repository issue discussions contain practical knowledge that is difficult to find by exact keywords. We evaluate a retrieval-augmented assistant on {setup['repository']} using {setup['answerable_queries']} intended-answerable and {setup['near_miss_queries']} near-miss questions. On the answerable subset, both dense and hybrid search improve over lexical search on paired retrieval measures under both AI judgment sets; their mutual difference is not reliable. Both AI judges rate more retrieval-assisted answers fully correct, although the baseline prompt may encourage evidence-based abstention. Near-miss answers still frequently accept false premises. The sample, corpus and model are narrow, and the reported human review lacks auditable row-level records. The retrieval, answer and near-miss tables below provide the numerical evidence.""", facts, metrics, bootstrap, outcomes, near, history)
    add("""## Introduction and research question

Issues and comments capture workarounds, failures and design discussions, but their vocabulary can differ from a user's description and reported behavior need not be a confirmed fix. We ask whether repository-specific retrieval improves answer correctness, evidence support, citation support and appropriate abstention relative to the same model without retrieval. We separately assess retrieval ranking, paired answer outcomes and judge disagreement. This observational evaluation concerns the frozen repository and questions, not all projects or future versions.""", facts)
    add("""## Background

BM25 ranks passages by lexical matching. Dense retrieval compares embeddings and can match similar descriptions with different words. Reciprocal-rank fusion combines ranked lists without requiring their scores to share a scale. Retrieval-augmented generation supplies retrieved text to a language model; citations can make claims inspectable, but a syntactically valid citation does not prove that the cited text supports the claim.""", metrics)
    add("""## System design

![Architecture](figures/architecture.svg)

The application collects issues and comments, excludes pull requests, writes a frozen snapshot and chunks passages for lexical and vector indexing. Issue titles accompany issue passages; comments are separate passages. Search combines the lexical and semantic ranks. The bounded LangGraph answer workflow can retrieve again, validate citation IDs against evidence and abstain. FastAPI exposes the application interface. **The paired answer experiment called the model directly, not the LangGraph workflow**; its findings do not establish the graph's abstention behavior. Architecture sources: [project README](../README.md), [handover](../HANDOVER.md), and [evaluation documentation](../evaluation/README.md).""", metrics, history)
    add(f"""## Data and construction

The frozen collection contains {setup['raw_issue_count']} issues, {setup['raw_comment_count']} comments and {setup['raw_passage_count']} raw passages; chunking produces {setup['chunked_passage_count']} passages with a maximum of {setup['chunked_max_tokens']} tokens, splitting {setup['chunked_split_passage_count']} original passages. It was collected at {setup['collected_at_utc']}. The index uses {setup['model_name']} at revision `{setup['model_revision']}`. These are newest issues from the frozen collection; they are not a representative sample of all repositories. Source: [setup facts](../evaluation/results_v2/package/setup_facts.csv); archive and manifest details: [frozen data](../evaluation/FROZEN_DATA.md).

Answerable source issues were selected by a seeded draw stratified by open/closed state after date, comment-count and body-length eligibility filters. Closed and open strata also differ in time period. Near-miss questions were anchored to real issues but introduce unsupported premises. The recorded checks used exact-term and lexical search over the snapshot, not semantic search or current public documentation, so absence from this corpus does not prove global nonexistence. See the [question report](../evaluation/textual_1000_v2_question_report.md).""", facts, question_report)
    add(f"""## Evaluation design

The questions were originally AI-drafted by Claude; the local `written_by` value Surya is an attribution alias, not evidence of human authorship. `checked_by` remains empty. Claude produced the original relevance and answer labels; GPT-6.1 Terra independently supplied the second AI labels, locally aliased Benny. Relevance set A is Claude; set B substitutes the second judge on its selected subset and retains Claude elsewhere. Neither set is a fully independent complete relabeling. The selected second-judge relevance subset is enriched for nonzero labels and is not a random sample. The first judge used excerpts and term-matched sentences for other pooled issues; the second-judge tools displayed capped evidence. The first questions and labels share a model family.

The user subsequently reported independent human agreement with Claude on all {setup['pool_pairs']} relevance pairs and {answer_count} answer rows. No individual review sheets, row-level judgments, reviewer identities, per-label counts, timing or blinding protocol were supplied. **[PLACEHOLDER: human-review sheets, rows, counts, reviewers, procedure and whether prior labels were visible.]** Earlier frozen agreement and answer-result documents state that no person graded the labels; they predate the user report, and the claims cannot be reconciled or audited from the preserved records. Human review of labels does not establish that the questions themselves were independently checked. The original relevance rubric says no second judge existed; later second-judge files supersede that historical statement. The second-judge relevance rubric asks for full issues and comments, but the completed tool displayed capped evidence. The primary relevance judge's model version and sampling seed are in the linked rubric and question report; they are not included among the package's numerical setup facts. Sources: [evaluation inventory](../evaluation/README.md), [question report](../evaluation/textual_1000_v2_question_report.md), [relevance agreement](../evaluation/textual_1000_v2_judge_agreement.md), [answer agreement](../evaluation/textual_1000_v2_answer_judge_agreement.md).

The pool has {setup['pool_pairs']} distinct question–issue pairs. Retrieval used {setup['top_k']} issue results per mode, {setup['passage_candidates']} passage candidates and reciprocal-rank fusion constant {setup['hybrid_rrf_constant']}. Precision counts both related and answer-bearing grades; Success requires an answer-bearing issue. nDCG uses graded relevance and a pool-based ideal ranking, so it is limited by the judgment pool. Answerable and near-miss strata are reported separately; near-miss success and nDCG are not interpreted because the design assigns no answer-bearing grades. Paired percentile bootstrap resamples questions together across modes; the saved contrast table gives its seed and resample count.

The paired answer run used {setup['base_model']}, context {setup['num_ctx']}, temperature {setup['temperature']}, prompt `{setup['prompt_version']}` and `{setup['thinking']}` in both conditions. No-retrieval received empty evidence and no citation IDs; retrieval used hybrid search with {setup['top_k_chunks']} chunks. The baseline received the same evidence-oriented instruction as the retrieval condition, potentially encouraging unsupported abstention. Citation-ID validity is a membership check, not an evidentiary-support judgment. Graders saw shuffled answers, although citations could reveal the condition. Source: [setup facts](../evaluation/results_v2/package/setup_facts.csv), [retrieval provenance](../evaluation/results_v2/provenance.json), [answer provenance](../evaluation/results_v2/answers/provenance.json), and [rubric](../evaluation/textual_1000_v2_answer_rubric_for_second_judge.md).""", facts, metrics, history, question_report, judge_history, answer_history, provenance, answer_provenance, rubric2)
    add("## Results\n\n### Retrieval on answerable questions\n\n" + table(
        read_csv(metrics), ["judgment_set", "mode", "precision_at_5", "ndcg_at_5",
                            "success_at_5", "query_count", "judged_items", "unjudged_items"])
        + "\n\nSource: [retrieval metrics](../evaluation/results_v2/package/retrieval_metrics.csv).",
        metrics)
    add("""On these questions, semantic and hybrid exceed lexical search in nDCG and success in both sets. Under set A, precision ties between semantic and hybrid; under set B, hybrid is higher. The ordering for nDCG and success is the same across sets. These are pooled AI-label results, not proof of general superiority. The figure's individual-mode intervals are percentile intervals; paired differences must instead be assessed by the contrast table.""", metrics)
    add("![Retrieval metrics and intervals](figures/retrieval_metrics.png)\n\nSource: [retrieval intervals](../evaluation/results_v2/package/retrieval_intervals.csv).",
        package("retrieval_intervals.csv"))
    add("### Paired retrieval contrasts\n\n" + table(read_csv(bootstrap), [
        "judgment_set", "metric", "contrast", "mean_difference", "ci_95_low",
        "ci_95_high", "resamples", "seed"])
        + "\n\nSource: [paired bootstrap](../evaluation/results_v2/package/paired_bootstrap.csv).",
        bootstrap)
    add("""The paired intervals for hybrid minus semantic include zero for both metrics and both judgment sets: **no reliable difference** is established for those comparisons. The corresponding comparisons of hybrid or semantic against lexical search have intervals above zero in this sample. Intervals do not correct for multiple comparisons.""", bootstrap)
    add("### Answers and citation support\n\n" + table(read_csv(outcomes), [
        "judge", "stratum", "condition", "yes", "partial", "no", "total"])
        + "\n\nSource: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).",
        outcomes)
    add("![Answer correctness](figures/answer_correctness.png)\n\nSource: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).", outcomes)
    add(table(read_csv(citation), ["judge", "stratum", "condition", "yes", "partial",
                                  "no", "na", "total", "citation_ids_valid"])
        + "\n\nSource: [citation support](../evaluation/results_v2/package/citation_support.csv).",
        citation)
    add("""    For answerable questions, both judges assign more fully correct labels to retrieval answers; this is a descriptive paired comparison under the particular prompt, not an estimate of an unbiased deployment effect. The package does not provide paired answer-effect intervals or per-condition aggregates for answer support and appropriate abstention, so those effects are not inferred here. The citation table also shows that valid identifiers can be associated with unsupported claims; validity for an answer with no citations is vacuous. The outcome categories describe correctness, not independently verified causal explanations. Answer-supported and abstention labels are retained in the [per-question saved reviews](../evaluation/README.md); the aggregate agreement table below includes both dimensions.""", outcomes, citation, history)
    add("### Questions with unsupported premises\n\n" + table(read_csv(near), [
        "judgment_set", "mode", "precision_at_5"])
        + "\n\nSource: [near-miss precision](../evaluation/results_v2/package/near_miss_precision.csv).",
        near)
    add("""Related retrieval results do not themselves verify the premise. The answer table and near-miss figure show correct, partial and incorrect responses for each judge and condition; the small subset cannot support a reliable claim that retrieval changes false-premise behavior. The categories are snapshot-relative, not a proof about current documentation.

![Near-miss behavior](figures/near_miss_behaviour.png)

Source: [answer outcomes](../evaluation/results_v2/package/answer_outcomes.csv).""", outcomes)
    add("### Agreement between AI judges\n\n" + table(read_csv(agreement), [
        "measure", "count", "exact_matches", "agreement", "kappa"])
        + "\n\nSource: [judge agreement](../evaluation/results_v2/package/judge_agreement.csv).",
        agreement)
    add("""![Judge confusion](figures/judge_confusion.png)

Source: [confusion table](../evaluation/results_v2/package/judge_confusion.csv). Relevance agreement is conditional on the selected subset, not an estimate for the whole pool. Answer agreement covers the saved answer rows. The judges differed on correctness, evidence support, citation support and abstention; agreement between models is not equivalent to correctness.""", package("judge_confusion.csv"), agreement)
    add("### Worked examples\n\nExamples are selected deterministically from the saved per-question table and both saved answer-judgment files; predicates are documented in the build script. They illustrate labels, not new grading.", questions)
    grade_sources = [ROOT / "evaluation" / "textual_1000_v2_answer_review_claude_filled.csv",
                     *[ROOT / "evaluation" / f"judge2_answers_part{i}.csv" for i in range(1, 5)],
                     ROOT / "evaluation" / "results_v2" / "answers" / "review_key.csv"]
    for kind, q, first, second in select_examples():
        add(f"""#### {kind.capitalize()}: {q['query_id']}

**Question:** {q['question']}

Set A lexical grades: `{q['A_bm25_grades']}`; hybrid grades: `{q['A_hybrid_grades']}`. Claude / GPT baseline correctness: `{first['baseline_correct']}` / `{second['baseline_correct']}`; retrieval correctness: `{first['answer_correct']}` / `{second['answer_correct']}`; retrieval citation support: `{first['citations_supported']}` / `{second['citations_supported']}`. Citation IDs and evidence are retained in the saved answer records.

**Claude's recorded reason:** {first['notes']}

**GPT's recorded reason:** {second['notes']}

**Without retrieval:** {q['no_retrieval_answer']}

**With retrieval:** {q['with_retrieval_answer']}

Sources: [per-question table](../evaluation/results_v2/package/per_question.csv), [evaluation inventory and saved review files](../evaluation/README.md).""", questions, history, *grade_sources)
    add("""## Discussion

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

The following questions are copied from the package; their classification is the study design, not an independently established ground truth.""", facts, metrics, bootstrap, outcomes, near, history, question_report, rubric, rubric2, provenance, answer_provenance)
    for row in read_csv(questions):
        add(f"- **{row['query_id']} ({row['stratum']}):** {row['question']}", questions)
    add("""### Example outputs

The full paired answers for the selected examples appear above. All paired answers and ranked issue grades are in the [per-question package table](../evaluation/results_v2/package/per_question.csv); the [answer JSONL](../evaluation/results_v2/answers/answers.jsonl) retains evidence and call details.

### Team contributions and formatting

**[PLACEHOLDER: team roles and individual contributions.]**

**[PLACEHOLDER: course-specific formatting requirements.]**

### Tool-use disclosure

Questions and stored labels were AI-produced as described above; answer generation used the recorded local model. This report and its reproducible construction code were prepared with an AI coding assistant using the saved records, without rerunning a model experiment or regrading. The reported human review is not supported by supplied individual records.

### Recorded discrepancies and unresolved records

The package's agreement comparison documents a discrepancy between the historical answer-correctness kappa and the recomputation; the latter is used here. The old summary's semantic nDCG for set B differs when rounded from the full-precision package value rather than from the already-rounded aggregate. Earlier AI-only review statements conflict with the later user-reported human check. See [agreement comparison](../evaluation/results_v2/package/agreement_report_comparison.csv), [retrieval intervals](../evaluation/results_v2/package/retrieval_intervals.csv), and [evaluation inventory](../evaluation/README.md).

Placeholders: human-review sheets, rows, counts, reviewers, timing and blinding; ZIP storage location; team roles and individual contributions; course-specific formatting.""",
        questions, facts, history, package("agreement_report_comparison.csv"),
        package("retrieval_intervals.csv"))
    return "\n\n".join(pieces) + "\n", numeric_count


def main() -> None:
    text, count = build()
    (REPORT / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    figures = REPORT / "figures"
    figures.mkdir(exist_ok=True)
    for name in ("retrieval_metrics", "answer_correctness", "near_miss_behaviour", "judge_confusion"):
        for suffix in ("png", "svg"):
            shutil.copyfile(package(f"{name}.{suffix}"), figures / f"{name}.{suffix}")
    print(f"Built report; validated {count} numeric tokens against declared sources.")


if __name__ == "__main__":
    main()
