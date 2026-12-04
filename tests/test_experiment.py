from __future__ import annotations

import json
from pathlib import Path

from app.experiment import (
    AnswerComparisonQuery,
    OpenAICompatibleAnswerProvider,
    compare_answers,
    write_comparison_jsonl,
    write_review_csv,
)
from app.generation import EvidencePassage, GeneratedAnswer
from app.search import SearchIndex
from scripts.render_comparison import render_comparison_html


class RecordingAnswerProvider:
    model = "test-model"

    def __init__(self) -> None:
        self.evidence_calls: list[list[EvidencePassage]] = []

    def generate(self, question: str, evidence: list[EvidencePassage]) -> GeneratedAnswer:
        self.evidence_calls.append(evidence)
        return GeneratedAnswer(
            answer="A test answer.",
            citation_ids=[evidence[0].passage_id] if evidence else [],
        )


def test_comparison_uses_same_provider_with_and_without_retrieved_evidence() -> None:
    search_index = SearchIndex.from_snapshot()
    provider = RecordingAnswerProvider()
    queries = [AnswerComparisonQuery("q1", "background task request ends")]

    rows = compare_answers(search_index, provider, queries, mode="bm25", top_k=2)

    assert len(provider.evidence_calls) == 2
    assert provider.evidence_calls[0] == []
    assert len(provider.evidence_calls[1]) == 2
    assert rows[0]["model"] == "test-model"
    assert rows[0]["no_retrieval"]["citation_ids"] == []
    assert rows[0]["with_retrieval"]["citation_ids"]
    assert rows[0]["retrieved_evidence"]


def test_write_comparison_jsonl_round_trips(tmp_path: Path) -> None:
    output_path = tmp_path / "nested" / "comparison.jsonl"
    row = {"query_id": "q1", "answer": "test"}

    write_comparison_jsonl(output_path, [row])

    assert json.loads(output_path.read_text(encoding="utf-8")) == row


def test_write_review_csv_creates_two_paired_review_rows(tmp_path: Path) -> None:
    output_path = tmp_path / "answer_review.csv"
    rows = [
        {
            "query_id": "q1",
            "question": "Question?",
            "model": "test-model",
            "no_retrieval": {"answer": "Baseline", "citation_ids": []},
            "with_retrieval": {"answer": "Grounded", "citation_ids": ["p1"]},
            "retrieved_evidence": [{"passage_id": "p1"}],
        }
    ]

    write_review_csv(output_path, rows)

    content = output_path.read_text(encoding="utf-8")
    assert "no_retrieval" in content
    assert "with_retrieval" in content
    assert "answer_supported" in content
    assert "appropriate_abstention" in content
    assert content.count("q1") == 2


def test_comparison_report_shows_both_conditions_and_escapes_content() -> None:
    rows = [
        {
            "query_id": "q1",
            "question": "How does <script> affect this?",
            "model": "local-model",
            "retrieval_mode": "bm25",
            "top_k": 1,
            "no_retrieval": {"answer": "<script>alert('x')</script>", "citation_ids": []},
            "with_retrieval": {"answer": "Evidence says <safe>.", "citation_ids": ["passage-1"]},
            "retrieved_evidence": [
                {
                    "passage_id": "passage-1",
                    "issue_number": 12,
                    "kind": "issue_body",
                    "source_url": "https://github.com/owner/repo/issues/12",
                    "text": "<img src=x onerror=alert(1)>",
                }
            ],
        }
    ]

    report = render_comparison_html(rows)

    assert "No retrieval" in report
    assert "With retrieval" in report
    assert "Retrieved evidence (1)" in report
    assert "&lt;script&gt;" in report
    assert "&lt;img src=x onerror=alert(1)&gt;" in report
    assert "<script>alert('x')</script>" not in report
    assert "Filter questions" in report


def test_openai_compatible_provider_sends_question_and_evidence() -> None:
    requests = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "choices": [
                        {"message": {"content": '{"answer":"supported","citation_ids":["p1"]}'}}
                    ]
                }
            ).encode("utf-8")

    def send_request(request, timeout):
        requests.append((request, timeout))
        return FakeResponse()

    provider = OpenAICompatibleAnswerProvider(
        api_key="test-key",
        model="test-model",
        base_url="https://example.test/v1/",
        request_sender=send_request,
    )
    evidence = [EvidencePassage("p1", 42, "comment", "https://example.test/42", "evidence text")]

    result = provider.generate("What happened?", evidence)

    request, timeout = requests[0]
    payload = json.loads(request.data)
    user_payload = json.loads(payload["messages"][1]["content"])
    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer test-key"
    assert timeout == 300
    assert payload["model"] == "test-model"
    assert user_payload["question"] == "What happened?"
    assert user_payload["evidence"][0]["passage_id"] == "p1"
    assert result == GeneratedAnswer(answer="supported", citation_ids=["p1"])