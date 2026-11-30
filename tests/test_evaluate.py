from __future__ import annotations

import csv
from math import log2
from pathlib import Path

import pytest

from app.search import IssueCard, SearchIndex
from scripts.evaluate import (
    EvalQuery,
    Judgment,
    build_judgment_map,
    build_pool_rows,
    evaluate_mode,
    load_judgments,
    load_queries,
    main,
    ndcg_at_k,
    precision_at_k,
    success_at_k,
    write_metrics_csv,
)


def test_metric_helpers_compute_expected_values() -> None:
    gains = [2, 1, 0, 0, 0]

    assert precision_at_k(gains, 5) == 0.4
    assert success_at_k(gains, 5) == 1.0
    assert ndcg_at_k(gains, [2, 1, 0, 0, 0], 5) == 1.0


def test_ndcg_uses_all_judged_items_for_ideal_ranking() -> None:
    assert ndcg_at_k([1], [1, 2], 5) == pytest.approx(1 / (3 + 1 / log2(3)))
    assert ndcg_at_k([0, 0], [0, 0], 5) == 0.0
    assert ndcg_at_k([2, 2], [2, 2, 2], 2) == 1.0


def test_metrics_count_zero_grade_as_judged_and_report_unjudged(monkeypatch) -> None:
    index = SearchIndex.from_snapshot()
    cards = [
        IssueCard(number, "title", "open", "url", "snippet", "passage", "source", 1.0)
        for number in (101, 202, 303)
    ]
    monkeypatch.setattr(SearchIndex, "search", lambda self, question, *, mode, top_k: cards)
    judgments = [
        Judgment("q1", 101, 1, False, "judge", ""),
        Judgment("q1", 202, 0, False, "judge", ""),
        Judgment("q1", 404, 2, True, "judge", ""),
    ]
    metrics = evaluate_mode(index, [EvalQuery("q1", "question")], build_judgment_map(judgments), mode="bm25")
    assert metrics.ndcg_at_5 == pytest.approx(1 / (3 + 1 / log2(3)))
    assert metrics.judged_items == 2
    assert metrics.unjudged_items == 1


def test_duplicate_judgments_are_not_silently_overwritten() -> None:
    judgments = [
        Judgment("q1", 101, 1, False, "alice", ""),
        Judgment("q1", 101, 2, True, "bob", ""),
    ]
    with pytest.raises(ValueError, match="Duplicate judgment"):
        build_judgment_map(judgments)


def test_metrics_csv_names_actual_cutoff_and_reports_unjudged(tmp_path: Path) -> None:
    index = SearchIndex.from_snapshot()
    judgments = build_judgment_map([Judgment("q1", 101, 2, True, "judge", "")])
    metrics = evaluate_mode(index, [EvalQuery("q1", "background task")], judgments, mode="bm25", top_k=3)
    path = tmp_path / "metrics.csv"
    write_metrics_csv(path, [metrics], top_k=3)
    with path.open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert "ndcg_at_3" in row
    assert int(row["unjudged_items"]) == metrics.unjudged_items


def test_metrics_cli_rejects_missing_query_judgments(tmp_path: Path, monkeypatch, capsys) -> None:
    queries_path = tmp_path / "queries.jsonl"
    queries_path.write_text('{"query_id":"q1","question":"one"}\n', encoding="utf-8")
    judgments_path = tmp_path / "judgments.csv"
    judgments_path.write_text("query_id,issue_number,relevance,supports_answer,judge,notes\n", encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "evaluate.py", "--queries", str(queries_path), "--judgments", str(judgments_path),
        "--snapshot-root", str(tmp_path), "--metrics-output", str(tmp_path / "metrics.csv"),
    ])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert "judgments" in capsys.readouterr().err
    assert not (tmp_path / "metrics.csv").exists()


def test_load_queries_and_judgments(tmp_path: Path) -> None:
    queries_path = tmp_path / "queries.jsonl"
    queries_path.write_text('{"query_id":"q1","question":"one"}\n', encoding="utf-8")
    judgments_path = tmp_path / "judgments.csv"
    judgments_path.write_text("query_id,issue_number,relevance,supports_answer,judge,notes\nq1,101,2,true,alice,good\n", encoding="utf-8")

    queries = load_queries(queries_path)
    judgments = load_judgments(judgments_path)

    assert queries == [EvalQuery(query_id="q1", question="one")]
    assert judgments == [Judgment(query_id="q1", issue_number=101, relevance=2, supports_answer=True, judge="alice", notes="good")]


def test_pool_rows_and_metrics_run_on_sample_fixture() -> None:
    search_index = SearchIndex.from_snapshot()
    queries = [
        EvalQuery(query_id="q1", question="background task request ends"),
        EvalQuery(query_id="q2", question="dotted query parameter validation"),
    ]
    judgments = [
        Judgment(query_id="q1", issue_number=101, relevance=2, supports_answer=True, judge="alice", notes="background task"),
        Judgment(query_id="q2", issue_number=202, relevance=2, supports_answer=True, judge="alice", notes="query param"),
    ]

    rows = build_pool_rows(search_index, queries, top_k=3, modes=["bm25"])
    judgments_by_query = build_judgment_map(judgments)
    metrics = evaluate_mode(search_index, queries, judgments_by_query, mode="bm25", top_k=5)

    assert rows
    assert metrics.mode == "bm25"
    assert metrics.precision_at_5 > 0
    assert metrics.ndcg_at_5 > 0
    assert metrics.success_at_5 > 0
