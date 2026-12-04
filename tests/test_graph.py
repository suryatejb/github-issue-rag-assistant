from __future__ import annotations

from dataclasses import dataclass

from app.generation import GeneratedAnswer, ask_question
from app.retrieval.bm25 import SearchHit
from app.search import IssueCard, group_hits_into_issue_cards


@dataclass
class FakeIndex:
    passage_hits_by_query: dict[str, list[SearchHit]]
    issue_lookup: dict[int, dict[str, str]]

    def search_passages(self, query: str, *, mode: str = "bm25", top_k: int = 5):
        return self.passage_hits_by_query.get(query, [])[:top_k]

    def search(self, query: str, *, mode: str = "bm25", top_k: int = 5):
        hits = self.search_passages(query, mode=mode, top_k=top_k * 3)
        return group_hits_into_issue_cards(hits, self.issue_lookup, top_k=top_k)

    @property
    def passages(self):
        all_hits = []
        for hits in self.passage_hits_by_query.values():
            all_hits.extend(hit.passage for hit in hits)
        return all_hits

    @property
    def enabled_modes(self):
        return ["bm25"]


@dataclass
class FakeAnswerProvider:
    answer: str
    citation_ids: list[str]

    def generate(self, question: str, evidence):
        return GeneratedAnswer(answer=self.answer, citation_ids=self.citation_ids)


def _build_issue_lookup() -> dict[int, dict[str, str]]:
    return {
        101: {"title": "Background task stops after response", "state": "open", "url": "https://github.com/fastapi/fastapi/issues/101"},
        202: {"title": "Query parameter parsing mismatch", "state": "closed", "url": "https://github.com/fastapi/fastapi/issues/202"},
    }


def test_graph_answers_on_first_search_when_evidence_is_sufficient() -> None:
    index = FakeIndex(
        passage_hits_by_query={
            "background task request ends": [
                SearchHit(
                    passage=_make_passage("comment-9001", 101, "comment", "https://github.com/fastapi/fastapi/issues/101#issuecomment-9001", "I saw the same behavior when the task closed over request-scoped state."),
                    score=2.0,
                )
            ]
        },
        issue_lookup=_build_issue_lookup(),
    )
    provider = FakeAnswerProvider(
        answer="Avoid request-scoped state in background tasks.",
        citation_ids=["comment-9001"],
    )

    result = ask_question(index, question="background task request ends", mode="bm25", top_k=5, provider=provider)

    assert result.answered is True
    assert result.attempts == 0
    assert result.trace == ["retrieved", "sufficient_evidence", "generated_answer", "validated_citations"]
    assert result.citations[0].passage_id == "comment-9001"
    assert result.results[0].issue_number == 101


def test_graph_rewrites_once_then_answers_on_second_search() -> None:
    index = FakeIndex(
        passage_hits_by_query={
            "background task request ends": [],
            "background task request ends request-scoped state": [
                SearchHit(
                    passage=_make_passage("comment-9001", 101, "comment", "https://github.com/fastapi/fastapi/issues/101#issuecomment-9001", "I saw the same behavior when the task closed over request-scoped state."),
                    score=2.0,
                )
            ],
        },
        issue_lookup=_build_issue_lookup(),
    )
    provider = FakeAnswerProvider(
        answer="Avoid request-scoped state in background tasks.",
        citation_ids=["comment-9001"],
    )

    result = ask_question(
        index,
        question="background task request ends",
        mode="bm25",
        top_k=5,
        provider=provider,
        query_rewriter=lambda state: "background task request ends request-scoped state",
    )

    assert result.answered is True
    assert result.attempts == 1
    assert result.trace == [
        "retrieved",
        "insufficient_evidence",
        "rewritten",
        "retrieved",
        "sufficient_evidence",
        "generated_answer",
        "validated_citations",
    ]
    assert result.citations[0].passage_id == "comment-9001"


def test_graph_abstains_after_second_search_when_evidence_remains_insufficient() -> None:
    index = FakeIndex(
        passage_hits_by_query={
            "background task request ends": [],
            "background task request ends request-scoped state": [],
        },
        issue_lookup=_build_issue_lookup(),
    )

    class FailingProvider:
        def generate(self, question: str, evidence):
            raise AssertionError("provider should not be called when evidence remains insufficient")

    result = ask_question(index, question="background task request ends", mode="bm25", top_k=5, provider=FailingProvider())

    assert result.answered is False
    assert result.attempts == 1
    assert result.trace == ["retrieved", "insufficient_evidence", "rewritten", "retrieved", "insufficient_evidence", "abstained"]
    assert result.citations == []


def _make_passage(passage_id: str, issue_number: int, kind: str, source_url: str, text: str):
    from app.models import Passage

    return Passage(
        passage_id=passage_id,
        issue_number=issue_number,
        kind=kind,
        source_url=source_url,
        text=text,
        position=0 if kind == "issue_body" else 1,
    )
