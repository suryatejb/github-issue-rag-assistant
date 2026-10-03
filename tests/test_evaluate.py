from __future__ import annotations

from pathlib import Path

from app.search import SearchIndex
from scripts.evaluate import (
    EvalQuery,
    Judgment,
    build_judgment_map,
    build_pool_rows,
    evaluate_mode,
    load_judgments,
    load_queries,
    ndcg_at_k,
    precision_at_k,
    success_at_k,
)


def test_metric_helpers_compute_expected_values() -> None:
    gains = [2, 1, 0, 0, 0]

    assert precision_at_k(gains, 5) == 0.4
    assert success_at_k(gains, 5) == 1.0
    assert ndcg_at_k(gains, 5) == 1.0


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
