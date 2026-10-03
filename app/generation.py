from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.search import IssueCard, SearchIndex
from app.retrieval.bm25 import SearchHit


@dataclass(slots=True)
class EvidencePassage:
    passage_id: str
    issue_number: int
    kind: str
    source_url: str
    text: str


@dataclass(slots=True)
class GeneratedAnswer:
    answer: str
    citation_ids: list[str]


@dataclass(slots=True)
class Citation:
    passage_id: str
    issue_number: int
    url: str
    quoted_excerpt: str


class AnswerProvider(Protocol):
    def generate(self, question: str, evidence: list[EvidencePassage]) -> GeneratedAnswer:
        raise NotImplementedError


class AnswerServiceUnavailableError(RuntimeError):
    pass


class UnavailableAnswerProvider:
    def generate(self, question: str, evidence: list[EvidencePassage]) -> GeneratedAnswer:
        raise AnswerServiceUnavailableError(
            "Answer generation is unavailable. Configure an answer provider to enable /api/ask."
        )


@dataclass(slots=True)
class AskResult:
    answer: str
    answered: bool
    citations: list[Citation]
    results: list[IssueCard]
    attempts: int
    trace: list[str]


def ask_question(
    search_index: SearchIndex,
    *,
    question: str,
    mode: str = "bm25",
    top_k: int = 5,
    provider: AnswerProvider | None = None,
) -> AskResult:
    provider = provider or UnavailableAnswerProvider()
    results = search_index.search(question, mode=mode, top_k=top_k)
    hits = search_index.search_passages(question, mode=mode, top_k=max(top_k * 3, top_k))
    trace = ["retrieved"]

    if not hits:
        trace.extend(["insufficient_evidence", "abstained"])
        return AskResult(
            answer="I found similar discussions, but I could not confirm a supported answer from the indexed material.",
            answered=False,
            citations=[],
            results=results,
            attempts=0,
            trace=trace,
        )

    evidence = [_make_evidence_passage(hit) for hit in hits]
    generated = provider.generate(question, evidence)
    trace.append("generated_answer")

    citations = _validate_citations(generated.citation_ids, hits)
    if not citations:
        trace.extend(["citation_validation_failed", "abstained"])
        return AskResult(
            answer="I found related discussions, but I could not validate a grounded answer from the cited passages.",
            answered=False,
            citations=[],
            results=results,
            attempts=1,
            trace=trace,
        )

    trace.append("validated_citations")
    return AskResult(
        answer=generated.answer,
        answered=True,
        citations=citations,
        results=results,
        attempts=1,
        trace=trace,
    )


def _make_evidence_passage(hit: SearchHit) -> EvidencePassage:
    passage = hit.passage
    return EvidencePassage(
        passage_id=passage.passage_id,
        issue_number=passage.issue_number,
        kind=passage.kind,
        source_url=passage.source_url,
        text=passage.text,
    )


def _validate_citations(citation_ids: list[str], hits: list[SearchHit]) -> list[Citation]:
    passage_lookup = {hit.passage.passage_id: hit.passage for hit in hits}
    citations: list[Citation] = []

    for citation_id in citation_ids:
        passage = passage_lookup.get(citation_id)
        if passage is None:
            return []
        citations.append(
            Citation(
                passage_id=passage.passage_id,
                issue_number=passage.issue_number,
                url=passage.source_url,
                quoted_excerpt=_quoted_excerpt(passage.text),
            )
        )

    return citations


def _quoted_excerpt(text: str, max_length: int = 240) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 1].rstrip() + "…"
