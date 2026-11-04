from __future__ import annotations

import json
import os
import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.generation import AnswerProvider, EvidencePassage, GeneratedAnswer
from app.search import SearchIndex


PROMPT_VERSION = "paired-answer-v1"
DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAICompatibleAnswerProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 300,
        request_sender: Callable[..., Any] = urlopen,
    ) -> None:
        if not api_key:
            raise ValueError("An API key is required to run the answer comparison.")
        if not model:
            raise ValueError("A model name is required to run the answer comparison.")
        self.api_key = api_key
        self.model = model
        self.endpoint = _chat_completions_url(base_url)
        self.timeout_seconds = timeout_seconds
        self.request_sender = request_sender

    @classmethod
    def from_environment(cls) -> "OpenAICompatibleAnswerProvider":
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", ""),
            base_url=os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL),
            timeout_seconds=float(os.getenv("OPENAI_TIMEOUT_SECONDS", "300")),
        )

    def generate(self, question: str, evidence: list[EvidencePassage]) -> GeneratedAnswer:
        system_prompt = (
            "Answer the user's question using the information available in this request. If GitHub "
            "issue evidence is supplied, use only that evidence and cite supporting passages by their "
            "exact passage_id. If no evidence is supplied, answer from general knowledge and do not "
            "invent citations. If you are unsure or evidence is insufficient, say so rather than guessing. "
            "Return only a JSON object with string key 'answer' and array-of-strings key 'citation_ids'."
        )

        user_payload = {
            "question": question,
            "evidence": [asdict(passage) for passage in evidence],
        }
        request_payload = json.dumps(
            {
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=True)},
                ],
            }
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=request_payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with self.request_sender(request, timeout=self.timeout_seconds) as response:
                response_payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise RuntimeError(f"Answer provider request failed with HTTP {exc.code}.") from exc
        except URLError as exc:
            raise RuntimeError("Could not connect to the answer provider.") from exc

        try:
            content = response_payload["choices"][0]["message"]["content"]
            answer_payload = json.loads(content)
            answer = answer_payload["answer"]
            citation_ids = answer_payload.get("citation_ids", [])
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Answer provider returned an invalid response; expected JSON answer and citation_ids.") from exc

        if not isinstance(answer, str) or not isinstance(citation_ids, list) or not all(
            isinstance(citation_id, str) for citation_id in citation_ids
        ):
            raise ValueError("Answer provider returned invalid answer or citation_ids values.")
        return GeneratedAnswer(answer=answer, citation_ids=citation_ids)


@dataclass(slots=True)
class AnswerComparisonQuery:
    query_id: str
    question: str


def compare_answers(
    search_index: SearchIndex,
    provider: AnswerProvider,
    queries: Iterable[AnswerComparisonQuery],
    *,
    mode: str = "bm25",
    top_k: int = 5,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for query in queries:
        hits = search_index.search_passages(query.question, mode=mode, top_k=top_k)[:top_k]
        evidence = [
            EvidencePassage(
                passage_id=hit.passage.passage_id,
                issue_number=hit.passage.issue_number,
                kind=hit.passage.kind,
                source_url=hit.passage.source_url,
                text=hit.passage.text,
            )
            for hit in hits
        ]

        baseline_answer = provider.generate(query.question, [])
        retrieval_answer = provider.generate(query.question, evidence)
        rows.append(
            {
                "query_id": query.query_id,
                "question": query.question,
                "model": getattr(provider, "model", provider.__class__.__name__),
                "prompt_version": PROMPT_VERSION,
                "retrieval_mode": mode,
                "top_k": top_k,
                "no_retrieval": asdict(baseline_answer),
                "with_retrieval": asdict(retrieval_answer),
                "retrieved_evidence": [asdict(passage) for passage in evidence],
            }
        )

    return rows


def write_comparison_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=True) + "\n")


def write_review_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "query_id",
        "question",
        "condition",
        "model",
        "answer",
        "citation_ids",
        "retrieved_passage_ids",
        "retrieved_evidence",
        "answer_correct",
        "answer_supported",
        "citations_supported",
        "appropriate_abstention",
        "judge",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            evidence_ids = [passage["passage_id"] for passage in row["retrieved_evidence"]]
            for condition in ("no_retrieval", "with_retrieval"):
                answer = row[condition]
                writer.writerow(
                    {
                        "query_id": row["query_id"],
                        "question": row["question"],
                        "condition": condition,
                        "model": row["model"],
                        "answer": answer["answer"],
                        "citation_ids": json.dumps(answer["citation_ids"]),
                        "retrieved_passage_ids": json.dumps(evidence_ids if condition == "with_retrieval" else []),
                        "retrieved_evidence": json.dumps(
                            row["retrieved_evidence"] if condition == "with_retrieval" else [],
                            ensure_ascii=True,
                        ),
                        "answer_correct": "",
                        "answer_supported": "",
                        "citations_supported": "",
                        "appropriate_abstention": "",
                        "judge": "",
                        "notes": "",
                    }
                )


def _chat_completions_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        return normalized
    return f"{normalized}/chat/completions"