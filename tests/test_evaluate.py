from __future__ import annotations

import csv
import hashlib
import json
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
    verify_v2_inputs,
    write_metrics_csv,
    write_per_query_csv,
    QueryMetrics,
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
    per_query = []
    metrics = evaluate_mode(
        index, [EvalQuery("q1", "question")], build_judgment_map(judgments),
        mode="bm25", per_query=per_query,
    )
    assert metrics.ndcg_at_5 == pytest.approx(1 / (3 + 1 / log2(3)))
    assert metrics.judged_items == 2
    assert metrics.unjudged_items == 1
    assert per_query[0].issue_numbers == [101, 202, 303]
    assert per_query[0].grades == [1, 0, None]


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


def test_per_query_csv_preserves_ordered_issue_grades(tmp_path: Path) -> None:
    path = tmp_path / "per_query.csv"
    write_per_query_csv(path, [
        QueryMetrics("q1", "semantic", [101, 202, 303], [2, 0, None], 0.2, 0.5, 1.0)
    ])
    with path.open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["top5_issue_numbers"] == "101;202;303"
    assert row["top5_grades"] == "2;0;"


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


def test_pool_and_metrics_use_same_explicit_passage_depth(monkeypatch) -> None:
    index = SearchIndex.from_snapshot()
    calls = []
    card = IssueCard(101, "title", "open", "url", "snippet", "passage", "source", 1.0)

    def search(self, question, *, mode, top_k, passage_candidates):
        calls.append((mode, top_k, passage_candidates))
        return [card]

    monkeypatch.setattr(SearchIndex, "search", search)
    queries = [EvalQuery("q1", "question")]
    counts = []
    rows = build_pool_rows(index, queries, modes=["bm25"], passage_candidates=50, counts=counts)
    judgments = build_judgment_map([Judgment("q1", 101, 2, True, "judge", "")])
    evaluate_mode(index, queries, judgments, mode="bm25", passage_candidates=50)
    assert calls == [("bm25", 5, 50), ("bm25", 5, 50)]
    assert len(rows) == 1 and counts[0].card_count == 1


def test_v2_query_hash_mismatch_refuses_pool_before_search(tmp_path: Path, monkeypatch, capsys) -> None:
    queries = tmp_path / "textual_1000_v2_queries.jsonl"
    queries.write_text('{"query_id":"changed","question":"changed"}\n', encoding="utf-8")
    provenance = tmp_path / "provenance.json"
    provenance.write_text('{"query_sha256":"not-the-hash"}', encoding="utf-8")
    monkeypatch.setattr("scripts.evaluate.V2_PROVENANCE", provenance)
    monkeypatch.setattr("sys.argv", [
        "evaluate.py", "--queries", str(queries), "--snapshot-root", str(tmp_path),
        "--command", "pool", "--pool-output", str(tmp_path / "pool.csv"),
    ])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert "SHA-256 mismatch" in capsys.readouterr().err
    assert not (tmp_path / "pool.csv").exists()


def test_v2_verifies_snapshot_and_index_content(tmp_path: Path) -> None:
    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    query = tmp_path / "queries.jsonl"
    query.write_text("{}\n", encoding="utf-8")
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    for name in ("issues.json", "comments.json", "passages.json", "semantic_index.json"):
        (snapshot / name).write_text("[]", encoding="utf-8")
    manifest = snapshot / "snapshot_manifest.json"
    manifest.write_text(json.dumps({"sha256": {
        name: digest(snapshot / name) for name in ("issues.json", "comments.json", "passages.json")
    }}), encoding="utf-8")
    index_manifest = tmp_path / "index_manifest.json"
    index_manifest.write_text(json.dumps({
        "index_file": "semantic_index.json", "index_sha256": digest(snapshot / "semantic_index.json"),
    }), encoding="utf-8")
    provenance = tmp_path / "provenance.json"
    provenance.write_text(json.dumps({
        "query_sha256": digest(query), "snapshot_manifest_sha256": digest(manifest),
        "index_manifest_file": index_manifest.name, "index_manifest_sha256": digest(index_manifest),
        "semantic_index_sha256": digest(snapshot / "semantic_index.json"),
    }), encoding="utf-8")
    verify_v2_inputs(query, snapshot, provenance)
    (snapshot / "comments.json").write_text('["changed"]', encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_v2_inputs(query, snapshot, provenance)
