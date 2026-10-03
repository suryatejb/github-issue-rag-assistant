from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.fixture_loader import build_passages, load_sample_fixture
from app.models import Passage
from app.retrieval.bm25 import BM25Index, SearchHit


@dataclass(slots=True)
class IssueCard:
    issue_number: int
    title: str
    state: str
    url: str
    snippet: str
    matched_passage_id: str
    source_url: str
    score: float


@dataclass(slots=True)
class SearchIndex:
    passages: list[Passage]
    bm25: BM25Index
    issue_lookup: dict[int, dict[str, Any]]

    @classmethod
    def from_snapshot(cls, snapshot_root: Path | None = None) -> "SearchIndex":
        passages, issue_lookup = load_search_documents(snapshot_root)
        return cls(passages=passages, bm25=BM25Index(passages), issue_lookup=issue_lookup)

    def search(self, query: str, *, mode: str = "bm25", top_k: int = 5) -> list[IssueCard]:
        hits = self.bm25.search(query, top_k=max(top_k * 3, top_k))
        return group_hits_into_issue_cards(hits, self.issue_lookup, top_k=top_k)


def load_search_documents(snapshot_root: Path | None = None) -> tuple[list[Passage], dict[int, dict[str, Any]]]:
    if snapshot_root is not None:
        snapshot = _latest_snapshot(snapshot_root)
        if snapshot is not None:
            return _load_passages_from_snapshot(snapshot)

    sample_fixture_path = Path("data/sample_fixture.json")
    issues, comments = load_sample_fixture(sample_fixture_path)
    passages = build_passages(issues, comments)
    issue_lookup = {
        issue.number: {
            "title": issue.title,
            "state": issue.state,
            "url": issue.html_url,
        }
        for issue in issues
    }
    return passages, issue_lookup


def group_hits_into_issue_cards(hits: list[SearchHit], issue_lookup: dict[int, dict[str, Any]], *, top_k: int) -> list[IssueCard]:
    grouped: dict[int, IssueCard] = {}

    for hit in hits:
        issue_number = hit.passage.issue_number
        metadata = issue_lookup.get(issue_number)
        if metadata is None:
            continue

        current = grouped.get(issue_number)
        if current is None or hit.score > current.score:
            grouped[issue_number] = IssueCard(
                issue_number=issue_number,
                title=metadata["title"],
                state=metadata["state"],
                url=metadata["url"],
                snippet=_make_snippet(hit.passage.text, hit.score),
                matched_passage_id=hit.passage.passage_id,
                source_url=hit.passage.source_url,
                score=hit.score,
            )

    cards = sorted(grouped.values(), key=lambda card: (-card.score, card.issue_number))
    return cards[:top_k]


def _make_snippet(text: str, score: float, max_length: int = 220) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 1].rstrip() + "…"


def _latest_snapshot(snapshot_root: Path) -> Path | None:
    if not snapshot_root.exists():
        return None

    candidates = [path for path in snapshot_root.iterdir() if path.is_dir()]
    if not candidates:
        return None

    return sorted(candidates)[-1]


def _load_passages_from_snapshot(snapshot_dir: Path) -> tuple[list[Passage], dict[int, dict[str, Any]]]:
    import json

    passages_payload = json.loads((snapshot_dir / "passages.json").read_text(encoding="utf-8"))
    issues_payload = json.loads((snapshot_dir / "issues.json").read_text(encoding="utf-8"))

    passages = [Passage.model_validate(item) for item in passages_payload]
    issue_lookup = {
        issue["number"]: {
            "title": issue["title"],
            "state": issue["state"],
            "url": issue["html_url"],
        }
        for issue in issues_payload
    }
    return passages, issue_lookup
