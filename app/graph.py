from __future__ import annotations

from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from app.generation import (
    AnswerProvider,
    AskResult,
    Citation,
    EvidencePassage,
    GeneratedAnswer,
    UnavailableAnswerProvider,
)
from app.retrieval.bm25 import SearchHit
from app.search import IssueCard, SearchIndex


class AskGraphState(TypedDict, total=False):
    original_question: str
    search_query: str
    mode: str
    top_k: int
    attempts: int
    retrieval_calls: int
    retrieved_passages: list[EvidencePassage]
    candidate_issues: list[IssueCard]
    evidence_assessment: dict[str, Any]
    generated_answer: GeneratedAnswer
    answer: str
    answered: bool
    citations: list[Citation]
    trace: list[str]
    abstain_reason: str


EvidenceAssessor = Callable[[AskGraphState], dict[str, Any]]
QueryRewriter = Callable[[AskGraphState], str]


def build_ask_graph(
    search_index: SearchIndex,
    *,
    provider: AnswerProvider | None = None,
    query_rewriter: QueryRewriter | None = None,
    evidence_assessor: EvidenceAssessor | None = None,
):
    provider = provider or UnavailableAnswerProvider()
    query_rewriter = query_rewriter or _default_query_rewriter
    evidence_assessor = evidence_assessor or _default_evidence_assessment

    workflow: StateGraph[AskGraphState] = StateGraph(AskGraphState)

    def retrieve(state: AskGraphState) -> AskGraphState:
        query = state.get("search_query", state["original_question"])
        mode = state["mode"]
        top_k = state["top_k"]
        candidate_count = max(top_k * 3, top_k)

        passage_hits = search_index.search_passages(query, mode=mode, top_k=candidate_count)
        issue_cards = search_index.search(query, mode=mode, top_k=top_k)

        return {
            "candidate_issues": issue_cards,
            "retrieved_passages": [_to_evidence_passage(hit) for hit in passage_hits],
            "retrieval_calls": state.get("retrieval_calls", 0) + 1,
            "trace": state.get("trace", []) + ["retrieved"],
        }

    def assess_evidence(state: AskGraphState) -> AskGraphState:
        assessment = evidence_assessor(state)
        trace = state.get("trace", []) + ["sufficient_evidence" if assessment.get("sufficient") else "insufficient_evidence"]
        return {"evidence_assessment": assessment, "trace": trace}

    def rewrite_query(state: AskGraphState) -> AskGraphState:
        rewritten_query = query_rewriter(state)
        return {
            "search_query": rewritten_query,
            "attempts": state.get("attempts", 0) + 1,
            "trace": state.get("trace", []) + ["rewritten"],
        }

    def generate_answer(state: AskGraphState) -> AskGraphState:
        generated = provider.generate(state["original_question"], state.get("retrieved_passages", []))
        return {
            "generated_answer": generated,
            "trace": state.get("trace", []) + ["generated_answer"],
        }

    def validate_citations(state: AskGraphState) -> AskGraphState:
        generated = state["generated_answer"]
        citations = _validate_citations(generated.citation_ids, state.get("retrieved_passages", []))
        if not citations:
            return {
                "answered": False,
                "abstain_reason": "I found related discussions, but I could not validate a grounded answer from the cited passages.",
                "trace": state.get("trace", []) + ["citation_validation_failed"],
            }

        return {
            "answer": generated.answer,
            "answered": True,
            "citations": citations,
            "trace": state.get("trace", []) + ["validated_citations"],
        }

    def abstain(state: AskGraphState) -> AskGraphState:
        assessment = state.get("evidence_assessment", {})
        reason = state.get("abstain_reason") or assessment.get(
            "reason",
            "I found similar discussions, but I could not confirm a supported answer from the indexed material.",
        )
        if state.get("answered"):
            return state
        return {
            "answer": reason,
            "answered": False,
            "citations": [],
            "trace": state.get("trace", []) + ["abstained"],
        }

    workflow.add_node("retrieve", retrieve)
    workflow.add_node("assess_evidence", assess_evidence)
    workflow.add_node("rewrite_query", rewrite_query)
    workflow.add_node("generate_answer", generate_answer)
    workflow.add_node("validate_citations", validate_citations)
    workflow.add_node("abstain", abstain)

    workflow.add_edge(START, "retrieve")
    workflow.add_edge("retrieve", "assess_evidence")
    workflow.add_conditional_edges(
        "assess_evidence",
        _route_after_assessment,
        {
            "generate_answer": "generate_answer",
            "rewrite_query": "rewrite_query",
            "abstain": "abstain",
        },
    )
    workflow.add_edge("rewrite_query", "retrieve")
    workflow.add_edge("generate_answer", "validate_citations")
    workflow.add_conditional_edges(
        "validate_citations",
        _route_after_validation,
        {
            "abstain": "abstain",
            "end": END,
        },
    )
    workflow.add_edge("abstain", END)

    return workflow.compile()


def run_ask_workflow(
    search_index: SearchIndex,
    *,
    question: str,
    mode: str = "bm25",
    top_k: int = 5,
    provider: AnswerProvider | None = None,
    query_rewriter: QueryRewriter | None = None,
    evidence_assessor: EvidenceAssessor | None = None,
) -> AskGraphState:
    graph = build_ask_graph(
        search_index,
        provider=provider,
        query_rewriter=query_rewriter,
        evidence_assessor=evidence_assessor,
    )
    initial_state: AskGraphState = {
        "original_question": question,
        "search_query": question,
        "mode": mode,
        "top_k": top_k,
        "attempts": 0,
        "retrieval_calls": 0,
        "trace": [],
    }
    return graph.invoke(initial_state)


def to_ask_result(state: AskGraphState) -> AskResult:
    return AskResult(
        answer=state.get("answer", ""),
        answered=state.get("answered", False),
        citations=state.get("citations", []),
        results=state.get("candidate_issues", []),
        attempts=state.get("attempts", 0),
        trace=state.get("trace", []),
    )


def _route_after_assessment(state: AskGraphState) -> str:
    assessment = state.get("evidence_assessment", {})
    if assessment.get("sufficient"):
        return "generate_answer"
    if state.get("attempts", 0) < 1 and state.get("retrieval_calls", 0) < 2:
        return "rewrite_query"
    return "abstain"


def _route_after_validation(state: AskGraphState) -> str:
    return "end" if state.get("answered") else "abstain"


def _default_evidence_assessment(state: AskGraphState) -> dict[str, Any]:
    passages = state.get("retrieved_passages", [])
    if not passages:
        return {
            "sufficient": False,
            "supporting_passage_ids": [],
            "reason": "No relevant passages were retrieved.",
        }

    supporting_ids = [passage.passage_id for passage in passages[:3]]
    return {
        "sufficient": True,
        "supporting_passage_ids": supporting_ids,
        "reason": "Retrieved passages are on topic and provide evidence to answer.",
    }


def _default_query_rewriter(state: AskGraphState) -> str:
    titles = [card.title for card in state.get("candidate_issues", [])[:2]]
    parts = [state["original_question"]]
    parts.extend(titles)
    return " ".join(part for part in parts if part).strip()


def _to_evidence_passage(hit: SearchHit) -> EvidencePassage:
    passage = hit.passage
    return EvidencePassage(
        passage_id=passage.passage_id,
        issue_number=passage.issue_number,
        kind=passage.kind,
        source_url=passage.source_url,
        text=passage.text,
    )


def _validate_citations(citation_ids: list[str], evidence: list[EvidencePassage]) -> list[Citation]:
    evidence_lookup = {passage.passage_id: passage for passage in evidence}
    citations: list[Citation] = []

    for citation_id in citation_ids:
        passage = evidence_lookup.get(citation_id)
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