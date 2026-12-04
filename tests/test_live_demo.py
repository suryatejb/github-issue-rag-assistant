import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import live_demo
from app.generation import EvidencePassage
from app.models import Passage
from app.retrieval.bm25 import SearchHit


@pytest.fixture
def demo(monkeypatch):
    question = {"question": "Why does it fail?", "stratum": "answerable",
                "no_retrieval_answer": "Saved baseline", "with_retrieval_answer": "Saved answer"}
    rows = {"tq10": question}
    labels = {"tq10": {101: SimpleNamespace(relevance=2)}}
    monkeypatch.setattr(live_demo, "demo_data", lambda: (None, rows, labels))
    hits = [
        SearchHit(Passage(passage_id="issue-101-body", issue_number=101, kind="issue_body",
                          source_url="https://github.com/example/repo/issues/101",
                          text="Evidence", position=0), 2.0),
        SearchHit(Passage(passage_id="issue-202-body", issue_number=202, kind="issue_body",
                          source_url="https://github.com/example/repo/issues/202",
                          text="Other evidence", position=0), 1.0),
    ]

    class FakeIndex:
        issue_lookup = {
            101: {"title": "First", "state": "open", "url": "https://github.com/example/repo/issues/101"},
            202: {"title": "Second", "state": "closed", "url": "https://github.com/example/repo/issues/202"},
        }

        def search_passages(self, query, *, mode, top_k, passage_candidates):
            assert query == question["question"]
            assert mode in ("bm25", "semantic", "hybrid")
            assert top_k == 5 and passage_candidates == 15
            return hits

    monkeypatch.setattr(live_demo, "search_index", lambda: FakeIndex())
    live_demo.retrieve.cache_clear()
    yield
    live_demo.retrieve.cache_clear()


@pytest.mark.parametrize("mode", ["bm25", "semantic", "hybrid"])
def test_retrieval_uses_question_specific_labels_and_marks_missing_unjudged(demo, mode):
    request = live_demo.AnswerRequest(question_id="tq10", condition="with_retrieval", mode=mode)
    result = live_demo.retrieve_issues(request)
    assert [card["relevance"] for card in result["cards"]] == [2, None]
    assert [item["passage_id"] for item in result["evidence"]] == ["issue-101-body", "issue-202-body"]


def test_conditions_use_same_question_and_only_retrieval_receives_evidence(demo, monkeypatch):
    calls = []

    def generate(question, evidence):
        calls.append((question, evidence))
        return {"answer": "Generated", "citation_ids": [], "invalid_citations": [],
                "prompt_tokens": 10, "completion_tokens": 3, "seconds": 0.1}

    monkeypatch.setattr(live_demo, "generate_answer", generate)
    for condition in ("no_retrieval", "with_retrieval"):
        result = live_demo.answer(live_demo.AnswerRequest(
            question_id="tq10", condition=condition, mode="hybrid"))
        assert result["answer"] == "Generated"
    assert calls[0] == ("Why does it fail?", [])
    assert calls[1][0] == calls[0][0]
    assert len(calls[1][1]) == 2


def test_unknown_question_and_model_failures_are_explicit(demo, monkeypatch):
    with pytest.raises(HTTPException) as unknown:
        live_demo.answer(live_demo.AnswerRequest(question_id="other", condition="no_retrieval"))
    assert unknown.value.status_code == 404

    def fail(*args):
        raise OSError("Ollama is unavailable")

    monkeypatch.setattr(live_demo, "generate_answer", fail)
    with pytest.raises(HTTPException) as error:
        live_demo.answer(live_demo.AnswerRequest(question_id="tq10", condition="with_retrieval"))
    assert error.value.status_code == 503
    assert "Ollama is unavailable" in error.value.detail
    assert live_demo.retrieve_issues(live_demo.AnswerRequest(
        question_id="tq10", condition="with_retrieval"))["cards"]


def test_local_model_call_flags_citations_not_in_evidence(monkeypatch):
    calls = []

    class FakeResponse:
        status = 200

        def read(self):
            return json.dumps({
                "choices": [{"message": {"content": json.dumps(
                    {"answer": "Some answer", "citation_ids": ["issue-101-body", "invented"]})},
                    "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 40, "completion_tokens": 10},
            }).encode()

    class FakeConnection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, path, body, headers):
            calls.append(json.loads(body))
            assert (method, path) == ("POST", "/v1/chat/completions")

        def getresponse(self):
            return FakeResponse()

        def close(self):
            pass

    monkeypatch.setattr(live_demo.http.client, "HTTPConnection", FakeConnection)
    evidence = [EvidencePassage("issue-101-body", 101, "issue_body", "local", "Evidence")]
    result = live_demo.generate_answer("Question", evidence)
    assert result["invalid_citations"] == ["invented"]
    assert calls[0]["reasoning_effort"] == "none"
    assert json.loads(calls[0]["messages"][1]["content"])["evidence"][0]["passage_id"] == "issue-101-body"
