from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Sequence

from app.models import Passage

from .bm25 import SearchHit


@dataclass(slots=True)
class RankedHit:
    passage: Passage
    score: float


def reciprocal_rank_fusion(rankings: Sequence[Sequence[SearchHit]], *, constant: float = 60.0) -> list[SearchHit]:
    passage_scores: dict[str, float] = defaultdict(float)
    passage_lookup: dict[str, Passage] = {}

    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            passage_lookup[hit.passage.passage_id] = hit.passage
            passage_scores[hit.passage.passage_id] += 1.0 / (constant + rank)

    fused_hits = [SearchHit(passage=passage_lookup[passage_id], score=score) for passage_id, score in passage_scores.items()]
    fused_hits.sort(key=lambda hit: (-hit.score, hit.passage.issue_number, hit.passage.position, hit.passage.passage_id))
    return fused_hits
