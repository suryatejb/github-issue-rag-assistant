from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.fixture_loader import build_passages, load_sample_fixture
from app.models import Passage
from app.retrieval.bm25 import BM25Index, SearchHit
from app.retrieval.dense import DenseIndex, HashingEmbeddingBackend
from app.retrieval.hybrid import reciprocal_rank_fusion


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
    semantic: DenseIndex | None = None
    stats: dict[str, Any] | None = None

    @classmethod
    def from_snapshot(cls, snapshot_root: Path | None = None) -> "SearchIndex":
        passages, issue_lookup, snapshot_dir, stats = load_search_documents(snapshot_root)
        semantic = _load_semantic_index(snapshot_dir, passages) if snapshot_dir is not None else None
        return cls(passages=passages, bm25=BM25Index(passages), issue_lookup=issue_lookup, semantic=semantic, stats=stats)

    @property
    def enabled_modes(self) -> list[str]:
        modes = ["bm25"]
        if self.semantic is not None:
            modes.extend(["semantic", "hybrid"])
        return modes

    def search(
        self, query: str, *, mode: str = "bm25", top_k: int = 5, passage_candidates: int | None = None
    ) -> list[IssueCard]:
        hits = self.search_passages(query, mode=mode, top_k=top_k, passage_candidates=passage_candidates)
        return group_hits_into_issue_cards(hits, self.issue_lookup, top_k=top_k)

    def search_passages(
        self, query: str, *, mode: str = "bm25", top_k: int = 5, passage_candidates: int | None = None
    ) -> list[SearchHit]:
        if passage_candidates is not None and passage_candidates < top_k:
            raise ValueError("passage_candidates must be at least top_k")
        candidate_count = passage_candidates if passage_candidates is not None else max(top_k * 3, top_k)

        if mode == "bm25":
            return self.bm25.search(query, top_k=candidate_count)
        if mode == "semantic":
            return self._require_semantic().search(query, top_k=candidate_count)
        if mode == "hybrid":
            semantic_hits = self._require_semantic().search(query, top_k=candidate_count)
            return reciprocal_rank_fusion([self.bm25.search(query, top_k=candidate_count), semantic_hits])

        raise ValueError(f"Unsupported search mode: {mode}")

    def _require_semantic(self) -> DenseIndex:
        if self.semantic is None:
            raise RuntimeError("Semantic index is unavailable. Run the index build command first.")
        return self.semantic


def load_search_documents(snapshot_root: Path | None = None) -> tuple[list[Passage], dict[int, dict[str, Any]], Path | None, dict[str, Any]]:
    if snapshot_root is not None:
        snapshot = _latest_snapshot(snapshot_root)
        if snapshot is not None:
            passages, issue_lookup = _load_passages_from_snapshot(snapshot)
            return passages, issue_lookup, snapshot, _load_snapshot_stats(snapshot, passages, issue_lookup)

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
    stats = {
        "source": "sample_fixture",
        "repository": "fastapi/fastapi",
        "snapshot_timestamp_utc": None,
        "issue_count": len(issues),
        "comment_count": len(comments),
        "passage_count": len(passages),
        "enabled_modes": ["bm25"],
    }
    return passages, issue_lookup, None, stats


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

    if (snapshot_root / "passages.json").is_file():
        return snapshot_root

    manifests = [
        path for path in snapshot_root.rglob("snapshot_manifest.json")
        if ".checkpoints" not in path.relative_to(snapshot_root).parts
    ]
    if manifests:
        snapshots = [manifest.parent for manifest in manifests]
        return max(snapshots, key=_snapshot_sort_key)

    passages_files = [
        path for path in snapshot_root.rglob("passages.json")
        if ".checkpoints" not in path.relative_to(snapshot_root).parts
    ]
    if not passages_files:
        return None

    return max((path.parent for path in passages_files), key=_snapshot_sort_key)


def _snapshot_sort_key(snapshot_dir: Path) -> tuple[str, str]:
    import json

    manifest_path = snapshot_dir / "snapshot_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        collected_at = manifest.get("collected_at_utc", "")
    else:
        collected_at = ""
    return collected_at, snapshot_dir.as_posix()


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


def _load_snapshot_stats(snapshot_dir: Path, passages: list[Passage], issue_lookup: dict[int, dict[str, Any]]) -> dict[str, Any]:
    import json

    manifest_path = snapshot_dir / "snapshot_manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    comment_count = sum(1 for passage in passages if passage.kind == "comment")
    issue_count = len(issue_lookup)
    return {
        "source": "snapshot",
        "repository": manifest.get("repository", "fastapi/fastapi"),
        "snapshot_timestamp_utc": manifest.get("collected_at_utc"),
        "issue_count": manifest.get("issue_count", issue_count),
        "comment_count": manifest.get("comment_count", comment_count),
        "passage_count": len(passages),
        "enabled_modes": ["bm25", "semantic", "hybrid"] if (snapshot_dir / "semantic_index.json").exists() else ["bm25"],
    }


def _load_semantic_index(snapshot_dir: Path, passages: list[Passage]) -> DenseIndex | None:
    semantic_path = snapshot_dir / "semantic_index.json"
    if not semantic_path.exists():
        return None

    try:
        return DenseIndex.load(snapshot_dir)
    except (ImportError, RuntimeError, FileNotFoundError, KeyError):
        # Keep BM25 usable if semantic support is not installed or the index is incomplete.
        return None
