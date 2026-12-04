"""Local, live Qwen comparison for selected frozen Textual questions."""

from __future__ import annotations

import csv
import hashlib
import http.client
import json
import logging
import time
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.generation import EvidencePassage
from app.search import SearchIndex, group_hits_into_issue_cards
from scripts.evaluate import build_judgment_map, load_judgments, load_queries, verify_v2_inputs
from scripts.paired_answers_v2 import MODEL, NUM_CTX, SYSTEM_PROMPT, parse_response


ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
RESULTS = EVAL / "results_v2"
PACKAGE = RESULTS / "package"
PREPARED_IDS = ("tq10", "tq02", "tq38", "tq18")
log = logging.getLogger(__name__)
app = FastAPI(title="Live issue answer comparison")


class AnswerRequest(BaseModel):
    question_id: str
    condition: Literal["no_retrieval", "with_retrieval"]
    mode: Literal["bm25", "semantic", "hybrid"] = "hybrid"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _verify_hash(path: Path, expected: str) -> None:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"Hash mismatch for {path.name}")


@lru_cache(maxsize=1)
def demo_data():
    provenance = _read_json(RESULTS / "provenance.json")
    snapshot = ROOT / provenance["input_files"]["snapshot_root"]
    verify_v2_inputs(EVAL / "textual_1000_v2_queries.jsonl", snapshot,
                     EVAL / "textual_1000_v2_provenance.json")
    judgments_path = EVAL / "textual_1000_v2_ai_judgments.csv"
    _verify_hash(judgments_path, provenance["sha256"]["judgments_A"])
    package_manifest = _read_json(PACKAGE / "manifest.json")
    question_path = PACKAGE / "per_question.csv"
    _verify_hash(question_path, package_manifest["outputs_sha256"]["per_question.csv"])
    with question_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    selected = {row["query_id"]: row for row in rows if row["query_id"] in PREPARED_IDS}
    if set(selected) != set(PREPARED_IDS):
        raise ValueError("The prepared question set is incomplete.")
    queries = {query.query_id: query.question
               for query in load_queries(EVAL / "textual_1000_v2_queries.jsonl")}
    if any(selected[qid]["question"] != queries.get(qid) for qid in PREPARED_IDS):
        raise ValueError("Prepared questions differ from the judged questions.")
    judgments = build_judgment_map(load_judgments(judgments_path))
    if any(qid not in judgments for qid in PREPARED_IDS):
        raise ValueError("A prepared question has no saved judgments.")
    return snapshot, selected, judgments


@lru_cache(maxsize=1)
def search_index() -> SearchIndex:
    snapshot, _, _ = demo_data()
    index = SearchIndex.from_snapshot(snapshot)
    if not all(mode in index.enabled_modes for mode in ("bm25", "semantic", "hybrid")):
        raise RuntimeError("The frozen semantic index is unavailable.")
    return index


def generate_answer(question: str, evidence: list[EvidencePassage]) -> dict:
    payload = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 512,
        "reasoning_effort": "none",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(
                {"question": question, "evidence": [asdict(item) for item in evidence]},
                ensure_ascii=True,
            )},
        ],
    }
    connection = http.client.HTTPConnection("127.0.0.1", 11434, timeout=300)
    started = time.monotonic()
    try:
        connection.request("POST", "/v1/chat/completions",
                           json.dumps(payload).encode("utf-8"),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned HTTP {response.status}: {body.decode('utf-8', errors='replace')[:500]}")
    finally:
        connection.close()
    result = json.loads(body)
    answer, citations, finish = parse_response(result)
    usage = result["usage"]
    if finish != "stop":
        raise ValueError(f"Model response did not finish normally: {finish}")
    if not answer.strip():
        raise ValueError("The model returned an empty answer.")
    if usage["prompt_tokens"] > NUM_CTX - 512:
        raise ValueError("The prompt was too close to the model's context limit.")
    evidence_ids = {item.passage_id for item in evidence}
    invalid = [citation for citation in citations if citation not in evidence_ids]
    return {
        "answer": answer, "citation_ids": citations, "invalid_citations": invalid,
        "prompt_tokens": usage["prompt_tokens"], "completion_tokens": usage["completion_tokens"],
        "seconds": round(time.monotonic() - started, 1),
    }


@app.get("/")
def page() -> FileResponse:
    return FileResponse(ROOT / "demo" / "live.html")


@app.get("/api/questions")
def questions():
    try:
        _, rows, _ = demo_data()
    except (OSError, ValueError, KeyError) as exc:
        log.exception("Could not load frozen demo questions")
        raise HTTPException(status_code=503, detail=f"Could not load frozen demo data: {exc}") from exc
    return [
        {"id": qid, "question": rows[qid]["question"], "stratum": rows[qid]["stratum"],
         "saved_no_retrieval": rows[qid]["no_retrieval_answer"],
         "saved_with_retrieval": rows[qid]["with_retrieval_answer"]}
        for qid in PREPARED_IDS
    ]


@lru_cache(maxsize=12)
def retrieve(question_id: str, mode: str):
    _, rows, judgments = demo_data()
    if question_id not in rows:
        raise HTTPException(status_code=404, detail="Choose a prepared question.")
    index = search_index()
    hits = index.search_passages(rows[question_id]["question"], mode=mode,
                                 top_k=5, passage_candidates=15)
    if not hits:
        raise RuntimeError("No passages were retrieved for this question.")
    evidence = [EvidencePassage(hit.passage.passage_id, hit.passage.issue_number,
                                hit.passage.kind, hit.passage.source_url, hit.passage.text)
                for hit in hits[:5]]
    cards = []
    for card in group_hits_into_issue_cards(hits, index.issue_lookup, top_k=5):
        label = judgments[question_id].get(card.issue_number)
        cards.append({"issue_number": card.issue_number, "title": card.title,
                      "state": card.state, "url": card.url,
                      "relevance": label.relevance if label is not None else None})
    return evidence, cards


@app.post("/api/retrieve")
def retrieve_issues(request: AnswerRequest):
    try:
        evidence, cards = retrieve(request.question_id, request.mode)
        return {"cards": cards, "evidence": [asdict(item) for item in evidence], "citation_ids": []}
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        log.exception("Retrieval failed for %s / %s", request.question_id, request.mode)
        raise HTTPException(status_code=503, detail=f"Retrieval failed: {exc}") from exc


@app.post("/api/answer")
def answer(request: AnswerRequest):
    try:
        _, rows, _ = demo_data()
        if request.question_id not in rows:
            raise HTTPException(status_code=404, detail="Choose a prepared question.")
        question = rows[request.question_id]["question"]
        evidence: list[EvidencePassage] = []
        cards = []
        if request.condition == "with_retrieval":
            evidence, cards = retrieve(request.question_id, request.mode)
        generated = generate_answer(question, evidence)
        return {**generated, "condition": request.condition, "mode": request.mode,
                "cards": cards, "evidence": [asdict(item) for item in evidence]}
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        log.exception("Live answer failed for %s / %s", request.question_id, request.condition)
        raise HTTPException(status_code=503, detail=f"Live {request.condition} answer failed: {exc}") from exc
