from __future__ import annotations

import json
import math
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, Sequence

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

from app.models import Passage

from .bm25 import SearchHit, tokenize


class EmbeddingBackend(Protocol):
    model_name: str

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        raise NotImplementedError


@dataclass(slots=True)
class HashingEmbeddingBackend:
    model_name: str = "hashing-embedding-backend"
    dimension: int = 32

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._encode_text(text) for text in texts]

    def _encode_text(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in tokenize(text):
            digest = hashlib.sha1(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimension
            direction = -1.0 if digest[4] % 2 else 1.0
            vector[bucket] += direction
        return _normalize(vector)


@dataclass(slots=True)
class SentenceTransformerEmbeddingBackend:
    model_name: str
    revision: str | None = None
    _model: SentenceTransformer | None = field(default=None, init=False, repr=False)

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:  # pragma: no cover - exercised when optional dependency is missing
                raise RuntimeError(
                    "sentence-transformers is not installed. Install the semantic extra to build a model-backed index."
                ) from exc
            if self.revision is None:
                self._model = SentenceTransformer(self.model_name)
            else:
                self._model = SentenceTransformer(self.model_name, revision=self.revision)

        vectors = self._model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=False, show_progress_bar=False)
        return [[float(value) for value in vector] for vector in vectors]


@dataclass(slots=True)
class DenseIndex:
    passages: list[Passage]
    vectors: list[list[float]]
    backend: EmbeddingBackend
    model_name: str
    passage_preparation: str

    @classmethod
    def build(
        cls,
        passages: Sequence[Passage],
        *,
        backend: EmbeddingBackend,
        passage_preparation: str = "normalized issue and comment text",
    ) -> "DenseIndex":
        vectors = backend.encode([passage.text for passage in passages])
        return cls(
            passages=list(passages),
            vectors=[list(vector) for vector in vectors],
            backend=backend,
            model_name=backend.model_name,
            passage_preparation=passage_preparation,
        )

    @classmethod
    def load(cls, index_dir: Path, *, backend: EmbeddingBackend | None = None) -> "DenseIndex":
        payload = json.loads((index_dir / "semantic_index.json").read_text(encoding="utf-8"))
        passages_payload = json.loads((index_dir / "passages.json").read_text(encoding="utf-8"))
        passage_by_id = {item["passage_id"]: Passage.model_validate(item) for item in passages_payload}
        ordered_passages = [passage_by_id[passage_id] for passage_id in payload["passage_ids"]]
        backend = backend or SentenceTransformerEmbeddingBackend(payload["model_name"], revision=payload.get("model_revision"))
        return cls(
            passages=ordered_passages,
            vectors=[[float(value) for value in vector] for vector in payload["vectors"]],
            backend=backend,
            model_name=payload["model_name"],
            passage_preparation=payload["passage_preparation"],
        )

    def save(self, index_dir: Path) -> Path:
        index_dir.mkdir(parents=True, exist_ok=True)
        passages_path = index_dir / "passages.json"
        passages_payload = [passage.model_dump(mode="json") for passage in self.passages]
        if passages_path.exists():
            if json.loads(passages_path.read_text(encoding="utf-8")) != passages_payload:
                raise ValueError("Existing snapshot passages do not match the index passages.")
        else:
            passages_path.write_text(json.dumps(passages_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        payload = {
            "model_name": self.model_name,
            "model_revision": getattr(self.backend, "revision", None),
            "passage_preparation": self.passage_preparation,
            "passage_ids": [passage.passage_id for passage in self.passages],
            "vectors": self.vectors,
        }
        path = index_dir / "semantic_index.json"
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def search(self, query: str, *, top_k: int = 5) -> list[SearchHit]:
        if not query.strip() or not self.passages:
            return []

        query_vector = self.backend.encode([query])[0]
        scored_hits = [
            SearchHit(passage=passage, score=_cosine_similarity(query_vector, vector))
            for passage, vector in zip(self.passages, self.vectors)
        ]
        scored_hits = [hit for hit in scored_hits if hit.score > 0]
        scored_hits.sort(key=lambda hit: (-hit.score, hit.passage.issue_number, hit.passage.position, hit.passage.passage_id))
        return scored_hits[:top_k]


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    dot_product = sum(l * r for l, r in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot_product / (left_norm * right_norm)


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return vector
    return [value / norm for value in vector]
