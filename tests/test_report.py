import importlib
import json

import pytest

from report import build_report


@pytest.fixture(scope="module")
def generated_report():
    if not (build_report.ROOT / "data" / "snapshots").is_dir():
        pytest.skip("Frozen snapshot inputs are unavailable")
    return build_report.build()


def test_report_number_checker_rejects_changes(tmp_path, monkeypatch, generated_report, capsys):
    monkeypatch.syspath_prepend(str(build_report.REPORT))
    checker = importlib.import_module("check_numbers")
    monkeypatch.setattr(checker, "REPORT", tmp_path)
    text, count = generated_report
    (tmp_path / "REPORT.md").write_text(text, encoding="utf-8")
    assert checker.main() == 0
    assert count == len(build_report.extract_numbers(text))
    changed = text.replace("0.6312", "0.6313", 1)
    assert changed != text
    (tmp_path / "REPORT.md").write_text(changed, encoding="utf-8")
    assert checker.main() == 1
    assert "FAIL" in capsys.readouterr().out


def test_selected_examples_are_distinct_and_satisfy_predicates(generated_report):
    examples = build_report.select_examples()
    assert [item[0] for item in examples] == [
        "retrieval gain", "search modes differ", "retrieval did not help", "unsupported citation"
    ]
    assert len({q["query_id"] for _, q, _, _ in examples}) == len(examples)
    gain, difference, no_help, unsupported = examples
    assert all(row["answer_correct"] == "yes" for row in gain[2:])
    assert all(row["baseline_correct"] != "yes" for row in gain[2:])
    assert ("2" in difference[1]["A_bm25_grades"].split(";")) != (
        "2" in difference[1]["A_hybrid_grades"].split(";"))
    assert all(row["answer_correct"] == "no" for row in no_help[2:])
    assert all(row["baseline_correct"] == "no" for row in no_help[2:])
    assert all(row["citations_supported"] == "no" and row["citation_ids_valid"] == "true"
               for row in unsupported[2:])
    rows = [json.loads(line) for line in (
        build_report.ROOT / "evaluation" / "results_v2" / "answers" / "answers.jsonl"
    ).read_text(encoding="utf-8").splitlines()]
    saved = next(row for row in rows if row["query_id"] == unsupported[1]["query_id"]
                 and row["condition"] == "with_retrieval")
    assert saved["citation_ids"]
    assert set(saved["citation_ids"]) <= {item["passage_id"] for item in saved["retrieved_evidence"]}


def test_report_contains_questions_tables_and_figures(generated_report):
    text, _ = generated_report
    assert text == (build_report.REPORT / "REPORT.md").read_text(encoding="utf-8")
    for row in build_report.read_csv(build_report.package("per_question.csv")):
        assert row["question"] in text
    for name in ("retrieval_metrics", "answer_correctness", "near_miss_behaviour", "judge_confusion"):
        assert (build_report.REPORT / "figures" / f"{name}.png").read_bytes() == (
            build_report.package(f"{name}.png").read_bytes())
    assert (build_report.REPORT / "figures" / "architecture.svg").is_file()
