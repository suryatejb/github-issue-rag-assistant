from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.main import health, index, search
from app.schemas import SearchRequest


def test_health_endpoint_reports_indexed_passages_and_modes() -> None:
    payload = health()

    assert payload.status == "ok"
    assert payload.indexed_passages >= 4
    assert payload.enabled_modes == ["bm25"]


def test_search_endpoint_returns_unique_issue_cards() -> None:
    payload = search(SearchRequest(question="background task request ends", mode="bm25", top_k=5))

    assert len(payload.results) == 1
    assert payload.results[0].issue_number == 101
    assert payload.results[0].matched_passage_id in {"issue-101-body", "comment-9001"}


def test_search_endpoint_rejects_unsupported_modes() -> None:
    with pytest.raises(HTTPException) as exc_info:
        search(SearchRequest(question="background task request ends", mode="semantic", top_k=5))

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Only bm25 is available in this milestone"


def test_index_returns_html() -> None:
    html = index()

    assert "GitHub Issue RAG Assistant" in html
