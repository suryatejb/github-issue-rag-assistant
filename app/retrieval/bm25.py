from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable

from app.models import Passage


TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_\.#+-]+")


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


@dataclass(slots=True)
class SearchHit:
    passage: Passage
    score: float


@dataclass(slots=True)
class PassageRecord:
    passage: Passage
    tokens: list[str]
    term_frequencies: dict[str, int]
    length: int


class BM25Index:
    def __init__(self, passages: Iterable[Passage], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.records = [self._build_record(passage) for passage in passages]
        self.document_count = len(self.records)
        self.average_length = (
            sum(record.length for record in self.records) / self.document_count if self.document_count else 0.0
        )
        self.document_frequency: dict[str, int] = {}
        for record in self.records:
            for term in record.term_frequencies:
                self.document_frequency[term] = self.document_frequency.get(term, 0) + 1

    def search(self, query: str, *, top_k: int = 5) -> list[SearchHit]:
        query_terms = tokenize(query)
        if not query_terms or not self.records:
            return []

        scored_hits = [SearchHit(passage=record.passage, score=self._score_record(record, query_terms)) for record in self.records]
        scored_hits = [hit for hit in scored_hits if hit.score > 0]
        scored_hits.sort(key=lambda hit: (-hit.score, hit.passage.issue_number, hit.passage.position, hit.passage.passage_id))
        return scored_hits[:top_k]

    def _build_record(self, passage: Passage) -> PassageRecord:
        tokens = tokenize(passage.text)
        term_frequencies: dict[str, int] = {}
        for token in tokens:
            term_frequencies[token] = term_frequencies.get(token, 0) + 1
        return PassageRecord(passage=passage, tokens=tokens, term_frequencies=term_frequencies, length=len(tokens))

    def _score_record(self, record: PassageRecord, query_terms: list[str]) -> float:
        score = 0.0
        for term in query_terms:
            term_frequency = record.term_frequencies.get(term)
            if not term_frequency:
                continue

            document_frequency = self.document_frequency.get(term, 0)
            if not document_frequency:
                continue

            idf = math.log(1 + (self.document_count - document_frequency + 0.5) / (document_frequency + 0.5))
            denominator = term_frequency + self.k1 * (1 - self.b + self.b * (record.length / (self.average_length or 1.0)))
            score += idf * (term_frequency * (self.k1 + 1)) / denominator

        return score
