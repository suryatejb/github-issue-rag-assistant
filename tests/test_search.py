from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace

from app.fixture_loader import build_passages, load_sample_fixture
from app.models import Passage
from app.retrieval.bm25 import BM25Index, SearchHit, tokenize
from app.retrieval.dense import DenseIndex, HashingEmbeddingBackend, SentenceTransformerEmbeddingBackend
from app.retrieval.hybrid import reciprocal_rank_fusion
from app.search import SearchIndex, _latest_snapshot, group_hits_into_issue_cards
from scripts.build_index import main as build_index_main


@dataclass
class CountingBackend:
    model_name: str = "counting-hashing-backend"
    dimension: int = 32

    def __post_init__(self) -> None:
        self.encode_calls = 0
        self._delegate = HashingEmbeddingBackend(model_name=self.model_name, dimension=self.dimension)

    def encode(self, texts):
        self.encode_calls += 1
        return self._delegate.encode(texts)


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
    assert hits[0].passage.passage_id in {"comment-9001", "issue-101-body"}


def test_dense_search_uses_precomputed_embeddings_once_per_query() -> None:
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    backend = CountingBackend()

    dense = DenseIndex.build(passages, backend=backend)
    calls_after_build = backend.encode_calls

    hits = dense.search("background task request ends", top_k=3)

    assert hits
    assert hits[0].passage.issue_number == 101
    assert backend.encode_calls == calls_after_build + 1


def test_sentence_transformer_backend_reuses_loaded_model(monkeypatch) -> None:
    loads = []

    class FakeModel:
        def __init__(self, name):
            loads.append(name)

        def encode(self, texts, **kwargs):
            return [[1.0] for _ in texts]

    monkeypatch.setitem(__import__("sys").modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=FakeModel))
    backend = SentenceTransformerEmbeddingBackend("test-model")
    assert backend.encode(["first"]) == [[1.0]]
    assert backend.encode(["second"]) == [[1.0]]
    assert loads == ["test-model"]


def test_dense_index_preserves_pinned_model_revision(tmp_path: Path, monkeypatch) -> None:
    loads = []

    class FakeModel:
        def __init__(self, name, *, revision):
            loads.append((name, revision))

        def encode(self, texts, **kwargs):
            return [[1.0] for _ in texts]

    monkeypatch.setitem(__import__("sys").modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=FakeModel))
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    backend = SentenceTransformerEmbeddingBackend("test-model", revision="test-revision")
    dense = DenseIndex.build(build_passages(issues, comments), backend=backend)
    dense.save(tmp_path)
    loaded = DenseIndex.load(tmp_path)
    loaded.search("question")
    assert loads == [("test-model", "test-revision"), ("test-model", "test-revision")]


def test_build_index_rejects_mismatched_chunking_model(tmp_path: Path, monkeypatch) -> None:
    import pytest

    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    (tmp_path / "passages.json").write_text(
        json.dumps([passage.model_dump(mode="json") for passage in passages]), encoding="utf-8"
    )
    (tmp_path / "issues.json").write_text(
        json.dumps([issue.model_dump(mode="json") for issue in issues]), encoding="utf-8"
    )
    (tmp_path / "snapshot_manifest.json").write_text(
        json.dumps({"embedding_model": "expected-model", "model_revision": "revision"}), encoding="utf-8"
    )
    monkeypatch.setattr("sys.argv", [
        "build_index.py", "--snapshot-root", str(tmp_path), "--model", "different-model",
    ])
    with pytest.raises(SystemExit, match="must match"):
        build_index_main()


def test_dense_index_roundtrip_persists_embeddings_and_metadata(tmp_path: Path) -> None:
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    backend = CountingBackend()

    dense = DenseIndex.build(passages, backend=backend, passage_preparation="normalized issue and comment text")
    path = dense.save(tmp_path)

    reloaded = DenseIndex.load(tmp_path, backend=backend)
    hits = reloaded.search("background task request ends", top_k=3)

    assert path.exists()
    assert reloaded.model_name == dense.model_name
    assert reloaded.passage_preparation == dense.passage_preparation
    assert hits[0].passage.issue_number == 101


def test_building_index_preserves_existing_snapshot_passage_bytes(tmp_path: Path) -> None:
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    passages_path = tmp_path / "passages.json"
    original = json.dumps([passage.model_dump(mode="json") for passage in passages], ensure_ascii=False)
    passages_path.write_text(original, encoding="utf-8")
    DenseIndex.build(passages, backend=CountingBackend()).save(tmp_path)
    assert passages_path.read_text(encoding="utf-8") == original


def test_reciprocal_rank_fusion_and_issue_grouping_remove_duplicates() -> None:
    issue_one_body = Passage(
        passage_id="issue-1-body",
        issue_number=1,
        kind="issue_body",
        source_url="https://example.com/issues/1",
        text="alpha beta",
        position=0,
    )
    issue_one_comment = Passage(
        passage_id="comment-1",
        issue_number=1,
        kind="comment",
        source_url="https://example.com/issues/1#comment-1",
        text="alpha gamma",
        position=1,
    )
    issue_two_body = Passage(
        passage_id="issue-2-body",
        issue_number=2,
        kind="issue_body",
        source_url="https://example.com/issues/2",
        text="delta epsilon",
        position=0,
    )

    bm25_hits = [
        SearchHit(passage=issue_one_body, score=3.0),
        SearchHit(passage=issue_two_body, score=2.0),
    ]
    dense_hits = [
        SearchHit(passage=issue_one_comment, score=0.9),
        SearchHit(passage=issue_one_body, score=0.8),
    ]

    fused_hits = reciprocal_rank_fusion([bm25_hits, dense_hits])
    issue_lookup = {
        1: {"title": "Alpha issue", "state": "open", "url": "https://example.com/issues/1"},
        2: {"title": "Delta issue", "state": "closed", "url": "https://example.com/issues/2"},
    }
    cards = group_hits_into_issue_cards(fused_hits, issue_lookup, top_k=5)

    assert [card.issue_number for card in cards] == [1, 2]
    assert cards[0].matched_passage_id in {"issue-1-body", "comment-1"}


def test_search_index_supports_semantic_and_hybrid_modes() -> None:
    issues, comments = load_sample_fixture(Path("data/sample_fixture.json"))
    passages = build_passages(issues, comments)
    issue_lookup = {
        issue.number: {"title": issue.title, "state": issue.state, "url": issue.html_url}
        for issue in issues
    }
    backend = CountingBackend()
    dense = DenseIndex.build(passages, backend=backend)
    search_index = SearchIndex(passages=passages, bm25=BM25Index(passages), issue_lookup=issue_lookup, semantic=dense)

    semantic_cards = search_index.search("background task request ends", mode="semantic", top_k=5)
    hybrid_cards = search_index.search("background task request ends", mode="hybrid", top_k=5)

    assert search_index.enabled_modes == ["bm25", "semantic", "hybrid"]
    assert semantic_cards
    assert semantic_cards[0].issue_number == 101
    assert hybrid_cards
    assert hybrid_cards[0].issue_number == 101
    assert len({card.issue_number for card in hybrid_cards}) == len(hybrid_cards)


def test_search_passage_depth_is_explicit_and_defaults_to_three_times_cutoff(monkeypatch) -> None:
    index = SearchIndex.from_snapshot()
    observed = []
    original = BM25Index.search

    def search(self, query, *, top_k):
        observed.append(top_k)
        return original(self, query, top_k=top_k)

    monkeypatch.setattr(BM25Index, "search", search)
    index.search("background task", top_k=5)
    index.search("background task", top_k=5, passage_candidates=50)
    assert observed == [15, 50]


def test_latest_snapshot_finds_newest_timestamp_nested_by_repository(tmp_path: Path) -> None:
    older = tmp_path / "owner_repo" / "20260101T000000Z"
    newer = tmp_path / "another_repo" / "20261101T000000Z"
    older.mkdir(parents=True)
    newer.mkdir(parents=True)
    (older / "snapshot_manifest.json").write_text(
        '{"collected_at_utc":"2026-01-01T00:00:00Z"}', encoding="utf-8"
    )
    (newer / "snapshot_manifest.json").write_text(
        '{"collected_at_utc":"2026-11-01T00:00:00Z"}', encoding="utf-8"
    )
    (older / "passages.json").write_text("[]", encoding="utf-8")
    (newer / "passages.json").write_text("[]", encoding="utf-8")

    assert _latest_snapshot(tmp_path) == newer


def test_latest_snapshot_ignores_incomplete_checkpoint(tmp_path: Path) -> None:
    incomplete = tmp_path / ".checkpoints" / "owner_repo" / "20261101T000000Z" / "snapshot"
    incomplete.mkdir(parents=True)
    (incomplete / "snapshot_manifest.json").write_text('{"collected_at_utc":"2026-11-01T00:00:00Z"}', encoding="utf-8")
    (incomplete / "passages.json").write_text("[]", encoding="utf-8")
    assert _latest_snapshot(tmp_path) is None
