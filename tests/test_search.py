from __future__ import annotations

from pathlib import Path

from app.fixture_loader import build_passages, load_sample_fixture
from app.retrieval.bm25 import BM25Index, tokenize
from app.search import SearchIndex, group_hits_into_issue_cards


def test_tokenize_preserves_technical_tokens() -> None:
    tokens = tokenize("ValueError in async code with fastapi.users.name")

    assert "valueerror" in tokens
    assert "async" in tokens
    assert "fastapi.users.name" in tokens


def test_bm25_search_returns_best_matching_passages() -> None:
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    index = BM25Index(passages)

    hits = index.search("background task request ends", top_k=3)

    assert hits
    assert hits[0].passage.issue_number == 101
    assert hits[0].passage.passage_id == "comment-9001" or hits[0].passage.passage_id == "issue-101-body"


def test_group_hits_into_unique_issue_cards() -> None:
    search_index = SearchIndex.from_snapshot()

    cards = search_index.search("background task request ends", top_k=5)

    assert cards
    assert [card.issue_number for card in cards] == [101]
    assert cards[0].matched_passage_id in {"issue-101-body", "comment-9001"}
