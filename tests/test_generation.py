from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi import HTTPException

from app.generation import AnswerServiceUnavailableError, GeneratedAnswer, ask_question
from app.main import ask
from app.schemas import AskRequest
from app.search import SearchIndex


@dataclass
class FakeAnswerProvider:
    answer: str
    citation_ids: list[str]
    should_raise: Exception | None = None

    def generate(self, question: str, evidence):
        if self.should_raise is not None:
            raise self.should_raise
        return GeneratedAnswer(answer=self.answer, citation_ids=self.citation_ids)


def test_supported_answer_returns_grounded_citations() -> None:
    search_index = SearchIndex.from_snapshot()
    provider = FakeAnswerProvider(
        answer="The comments suggest the task should avoid request-scoped state.",
        citation_ids=["comment-9001"],
    )

    result = ask_question(
        search_index,
        question="background task request ends",
        mode="bm25",
        top_k=5,
        provider=provider,
    )

    assert result.answered is True
    assert result.answer.startswith("The comments suggest")
    assert result.attempts == 0
    assert result.trace == ["retrieved", "sufficient_evidence", "generated_answer", "validated_citations"]
    assert result.citations[0].passage_id == "comment-9001"
    assert result.citations[0].issue_number == 101
    assert result.citations[0].url.endswith("#issuecomment-9001")
    assert result.results
    assert result.results[0].issue_number == 101


def test_missing_evidence_abstains_without_calling_provider() -> None:
    search_index = SearchIndex.from_snapshot()

    class FailingProvider:
        def generate(self, question: str, evidence):
            raise AssertionError("provider should not be called when no evidence is found")

    result = ask_question(
        search_index,
        question="zxqv asdfgh qwerty plmno",
        mode="bm25",
        top_k=5,
        provider=FailingProvider(),
        query_rewriter=lambda state: state["original_question"],
    )

    assert result.answered is False
    assert result.citations == []
    assert result.trace == ["retrieved", "insufficient_evidence", "rewritten", "retrieved", "insufficient_evidence", "abstained"]
    assert "No relevant passages" in result.answer


def test_invalid_citation_id_rejected() -> None:
    search_index = SearchIndex.from_snapshot()
    provider = FakeAnswerProvider(
        answer="This answer should not validate.",
        citation_ids=["does-not-exist"],
    )

    result = ask_question(
        search_index,
        question="background task request ends",
        mode="bm25",
        top_k=5,
        provider=provider,
    )

    assert result.answered is False
    assert result.citations == []
    assert result.trace == ["retrieved", "sufficient_evidence", "generated_answer", "citation_validation_failed", "abstained"]
    assert "could not validate" in result.answer


def test_provider_failure_becomes_service_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main as app_main

    class BrokenProvider:
        def generate(self, question: str, evidence):
            raise AnswerServiceUnavailableError("answer backend is unavailable")

    monkeypatch.setattr(app_main, "answer_provider", BrokenProvider())

    with pytest.raises(HTTPException) as exc_info:
        ask(AskRequest(question="background task request ends", mode="bm25", top_k=5))

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "answer backend is unavailable"
