from __future__ import annotations

import pytest
from fastapi import HTTPException

import app.main as app_main
from app.main import health, index, search, stats
from app.schemas import SearchRequest
from app.search import SearchIndex


@pytest.fixture(autouse=True)
def use_sample_search_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_main, "search_index", SearchIndex.from_snapshot())


def test_health_endpoint_reports_indexed_passages_and_modes() -> None:
    payload = health()

    assert payload.status == "ok"
    assert payload.indexed_passages >= 4
    assert payload.enabled_modes == ["bm25"]


def test_search_endpoint_returns_unique_issue_cards() -> None:
    payload = search(SearchRequest(question="background task request ends", mode="bm25", top_k=5))

    assert payload is not None
    assert len(payload.results) == 1
    assert payload.results[0].issue_number == 101
    assert payload.results[0].matched_passage_id in {"issue-101-body", "comment-9001"}


def test_search_endpoint_rejects_unsupported_modes() -> None:
    with pytest.raises(HTTPException) as exc_info:
        search(SearchRequest(question="background task request ends", mode="semantic", top_k=5))

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Semantic index is unavailable. Run the index build command first."


def test_stats_endpoint_reports_snapshot_summary() -> None:
    payload = stats()

    assert payload.repository == "fastapi/fastapi"
    assert payload.issue_count >= 2
    assert payload.comment_count >= 2
    assert payload.passage_count >= 4
    assert payload.enabled_modes == ["bm25"]


def test_index_returns_html() -> None:
    html = index()

    assert "GitHub Issue RAG Assistant" in html
