from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.search import IssueCard, SearchIndex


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
    query_rewriter=None,
    evidence_assessor=None,
) -> AskResult:
    from app.graph import run_ask_workflow, to_ask_result

    state = run_ask_workflow(
        search_index,
        question=question,
        mode=mode,
        top_k=top_k,
        provider=provider,
        query_rewriter=query_rewriter,
        evidence_assessor=evidence_assessor,
    )
    return to_ask_result(state)
