from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import re
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from app.experiment import PROMPT_VERSION
from app.generation import EvidencePassage
from app.search import SearchIndex
from scripts.evaluate import load_queries, verify_v2_inputs


ROOT = Path(__file__).resolve().parents[1]
EVALUATION = ROOT / "evaluation"
OUT = EVALUATION / "results_v2" / "answers"
SNAPSHOT = ROOT / "data" / "derived_snapshots" / "Textualize_textual" / "20261130T221009.709454Z-minilm-l6-v2-255"
MODEL = "qwen3-8b-answer-v2-ctx8192:latest"
NUM_CTX = 8192
SHUFFLE_SEED = 20261206
ENDPOINT = "http://127.0.0.1:11434"
SYSTEM_PROMPT = (
    "Answer the user's question using the information available in this request. If GitHub "
    "issue evidence is supplied, use only that evidence and cite supporting passages by their "
    "exact passage_id. If no evidence is supplied, answer from general knowledge and do not "
    "invent citations. If you are unsure or evidence is insufficient, say so rather than guessing. "
    "Return only a JSON object with string key 'answer' and array-of-strings key 'citation_ids'."
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def post(path: str, payload: dict[str, Any], *, timeout: float = 600) -> dict[str, Any]:
    request = Request(
        ENDPOINT + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError(f"Unexpected response from {path}")
    return result


def tokenizer_from_model(model_info: dict[str, Any]) -> Any:
    from transformers import Qwen2Tokenizer

    tokens = model_info["tokenizer.ggml.tokens"]
    token_types = model_info["tokenizer.ggml.token_type"]
    return Qwen2Tokenizer(
        vocab={token: index for index, token in enumerate(tokens)},
        merges=[tuple(merge.split(" ")) for merge in model_info["tokenizer.ggml.merges"]],
        additional_special_tokens=[
            token for token, token_type in zip(tokens, token_types) if token_type in (3, 4)
        ],
    )


def render_prompt(question: str, evidence: list[dict[str, Any]]) -> tuple[str, str]:
    content = json.dumps({"question": question, "evidence": evidence}, ensure_ascii=True)
    rendered = (
        f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
        f"<|im_start|>user\n{content} /no_think<|im_end|>\n"
        "<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )
    return content, rendered


def parse_response(response: dict[str, Any]) -> tuple[str, list[str], str]:
    choice = response["choices"][0]
    message = choice["message"]
    if message.get("reasoning"):
        raise ValueError("The supposedly non-thinking response contains reasoning.")
    content = message["content"]
    payload = json.loads(content)
    answer, citations = payload["answer"], payload["citation_ids"]
    if not isinstance(answer, str) or not isinstance(citations, list) or not all(
        isinstance(citation, str) for citation in citations
    ):
        raise ValueError("Response answer or citation_ids has an invalid type.")
    return answer, citations, choice["finish_reason"]


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_completed(path: Path, questions: dict[str, str]) -> dict[tuple[str, str], dict[str, Any]]:
    completed: dict[tuple[str, str], dict[str, Any]] = {}
    if not path.exists():
        return completed
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = (row["query_id"], row["condition"])
        if key in completed or row["question"] != questions.get(key[0]) or key[1] not in (
            "no_retrieval", "with_retrieval"
        ):
            raise ValueError(f"Invalid or duplicate completed row: {key}")
        if row["prompt_tokens"] > NUM_CTX - 512 or row["prompt_truncated"]:
            raise ValueError(f"Prior completed row was flagged: {key}")
        completed[key] = row
    return completed


def is_abstention(answer: str) -> bool:
    return bool(re.search(
        r"\b(?:i (?:cannot|can't|am unable to|do not know|don't know|am unsure|am uncertain)|"
        r"(?:cannot|can't|unable to) (?:answer|determine|confirm|provide|identify|tell)|"
        r"(?:not enough|insufficient) (?:information|evidence|details)|"
        r"no (?:relevant |provided )?(?:evidence|information))\b",
        answer, flags=re.IGNORECASE,
    ))


def write_review(rows: list[dict[str, Any]]) -> None:
    shuffled = list(rows)
    random.Random(SHUFFLE_SEED).shuffle(shuffled)
    fields = [
        "review_id", "query_id", "question", "answer", "citation_ids", "citation_ids_valid",
        "abstained", "answer_correct", "answer_supported", "citations_supported",
        "appropriate_abstention", "judge", "notes",
    ]
    with (OUT / "review.csv").open("w", encoding="utf-8", newline="") as review_file, (
        OUT / "review_key.csv"
    ).open("w", encoding="utf-8", newline="") as key_file:
        review, key = csv.DictWriter(review_file, fieldnames=fields), csv.DictWriter(
            key_file, fieldnames=["review_id", "query_id", "condition"]
        )
        review.writeheader()
        key.writeheader()
        for index, row in enumerate(shuffled, start=1):
            review_id = f"R{index:03d}"
            evidence_ids = {item["passage_id"] for item in row["retrieved_evidence"]}
            review.writerow({
                "review_id": review_id, "query_id": row["query_id"], "question": row["question"],
                "answer": row["answer"], "citation_ids": json.dumps(row["citation_ids"]),
                "citation_ids_valid": str(all(citation in evidence_ids for citation in row["citation_ids"])).lower(),
                "abstained": str(is_abstention(row["answer"])).lower(),
            })
            key.writerow({"review_id": review_id, "query_id": row["query_id"], "condition": row["condition"]})


def finalize(rows: list[dict[str, Any]], manifest_path: Path) -> None:
    write_review(rows)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["status"] = "complete"
    manifest["validation"] = {
        "answer_count": len(rows),
        "maximum_prompt_tokens": max(row["prompt_tokens"] for row in rows),
        "close_to_limit_count": sum(row["prompt_close_to_limit"] for row in rows),
        "prompt_truncated_count": sum(row["prompt_truncated"] for row in rows),
        "abstention_detection": "Explicit uncertainty/insufficient-evidence phrase heuristic; requires human review.",
    }
    manifest["counts"] = {
        condition: {
            "answers": len(selected),
            "answers_with_citations": sum(bool(row["citation_ids"]) for row in selected),
            "detected_abstentions": sum(is_abstention(row["answer"]) for row in selected),
            "empty_answers": sum(not row["answer"].strip() for row in selected),
        }
        for condition in ("no_retrieval", "with_retrieval")
        for selected in [[row for row in rows if row["condition"] == condition]]
    }
    manifest["output_sha256"] = {
        name: sha256(OUT / name) for name in ("answers.jsonl", "review.csv", "review_key.csv")
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run() -> None:
    provenance_path = EVALUATION / "textual_1000_v2_provenance.json"
    query_path = EVALUATION / "textual_1000_v2_queries.jsonl"
    reference = verify_v2_inputs(query_path, SNAPSHOT, provenance_path)
    pool_path = EVALUATION / "textual_1000_v2_pool.csv"
    if sha256(pool_path) != reference["pool_sha256"]:
        raise ValueError("Pool hash does not match v2 provenance.")
    queries = load_queries(query_path)
    if len(queries) != 40 or len({query.query_id for query in queries}) != 40:
        raise ValueError("Expected 40 unique queries.")
    info = post("/api/show", {"model": MODEL, "verbose": True})
    parameters = info["parameters"]
    if not re.search(r"(?m)^num_ctx\s+8192\s*$", parameters):
        raise ValueError("Configured model does not explicitly have num_ctx 8192.")
    tokenizer = tokenizer_from_model(info["model_info"])
    with urlopen(ENDPOINT + "/api/tags", timeout=10) as response:
        tags = json.load(response)["models"]
    model_digest = next((item["digest"] for item in tags if item["name"] == MODEL), None)
    if model_digest is None:
        raise ValueError(f"Configured model {MODEL} is absent from Ollama.")
    config = {
        "model": MODEL, "base_model": "qwen3:8b", "model_digest": model_digest, "model_parameters": parameters,
        "model_template_sha256": hashlib.sha256(info["template"].encode("utf-8")).hexdigest(),
        "model_info": {key: value for key, value in info["model_info"].items()
                       if not isinstance(value, list)},
        "prompt_version": PROMPT_VERSION,
        "system_prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        "thinking": "reasoning_effort=none; Ollama Qwen template appends /no_think",
        "sampling": {"temperature": 0, "max_tokens": 512, "reasoning_effort": "none"},
        "num_ctx": NUM_CTX, "top_k_chunks": 5, "passage_candidates": 15,
        "retrieval_mode": "hybrid", "rrf_constant": 60.0, "shuffle_seed": SHUFFLE_SEED,
        "endpoint": ENDPOINT + "/v1/chat/completions",
        "input_sha256": {
            "queries": sha256(query_path), "pool": sha256(pool_path),
            "reference_provenance": sha256(provenance_path),
            "snapshot_manifest": sha256(SNAPSHOT / "snapshot_manifest.json"),
            "issues": sha256(SNAPSHOT / "issues.json"), "comments": sha256(SNAPSHOT / "comments.json"),
            "passages": sha256(SNAPSHOT / "passages.json"),
            "index_manifest": sha256(EVALUATION / reference["index_manifest_file"]),
            "semantic_index": sha256(SNAPSHOT / "semantic_index.json"),
        },
        "git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip(),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "provenance.json"
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        config["git_commit"] = previous["configuration"]["git_commit"]
        if previous["configuration"] != config:
            raise ValueError("Resume configuration differs from the original run.")
    else:
        manifest_path.write_text(json.dumps({"configuration": config, "status": "in_progress"}, indent=2) + "\n",
                                 encoding="utf-8")
    output = OUT / "answers.jsonl"
    completed = read_completed(output, {query.query_id: query.question for query in queries})
    index = SearchIndex.from_snapshot(SNAPSHOT)
    if index.enabled_modes != reference["search"]["modes"]:
        raise ValueError("Frozen snapshot semantic index is unavailable.")
    failures: list[str] = []
    for query in queries:
        if all((query.query_id, condition) in completed for condition in ("no_retrieval", "with_retrieval")):
            continue
        evidence = [
            asdict(EvidencePassage(hit.passage.passage_id, hit.passage.issue_number, hit.passage.kind,
                                   hit.passage.source_url, hit.passage.text))
            for hit in index.search_passages(query.question, mode="hybrid", top_k=5, passage_candidates=15)[:5]
        ]
        if len(evidence) != 5:
            raise ValueError(f"Expected five evidence chunks for {query.query_id}, got {len(evidence)}")
        for condition in ("no_retrieval", "with_retrieval"):
            key = (query.query_id, condition)
            if key in completed:
                continue
            selected = evidence if condition == "with_retrieval" else []
            user_content, rendered = render_prompt(query.question, selected)
            count = len(tokenizer.encode(rendered, add_special_tokens=False))
            if count > NUM_CTX - 512:
                append_jsonl(OUT / "errors.jsonl", {
                    "query_id": query.query_id, "condition": condition, "error": "prompt_near_context_limit",
                    "prompt_tokens_preflight": count, "num_ctx": NUM_CTX,
                })
                raise RuntimeError(f"Prompt flagged for {query.query_id}/{condition}: {count} tokens")
            request = {
                "model": MODEL, "temperature": 0, "max_tokens": 512, "reasoning_effort": "none",
                "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                             {"role": "user", "content": user_content}],
            }
            response: dict[str, Any] | None = None
            started = time.perf_counter()
            try:
                response = post("/v1/chat/completions", request)
                duration = time.perf_counter() - started
                usage = response["usage"]
                actual = usage["prompt_tokens"]
                if actual != count or actual > NUM_CTX - 512:
                    append_jsonl(OUT / "errors.jsonl", {
                        "query_id": query.query_id, "condition": condition, "error": "prompt_count_mismatch_or_flag",
                        "prompt_tokens_preflight": count, "prompt_tokens_reported": actual, "num_ctx": NUM_CTX,
                    })
                    raise RuntimeError(f"Prompt token mismatch or flag for {query.query_id}/{condition}: {count} vs {actual}")
                answer, citations, finish = parse_response(response)
                row = {
                    "query_id": query.query_id, "question": query.question, "condition": condition,
                    "answer": answer, "citation_ids": citations, "retrieved_evidence": selected,
                    "model": MODEL, "prompt_version": PROMPT_VERSION, "num_ctx": NUM_CTX,
                    "prompt_tokens": actual, "prompt_tokens_preflight": count,
                    "completion_tokens": usage["completion_tokens"], "prompt_truncated": False,
                    "prompt_close_to_limit": False, "response_time_seconds": duration,
                    "finish_reason": finish,
                }
                append_jsonl(output, row)
                completed[key] = row
                print(f"{query.query_id} {condition}: {actual} prompt tokens; {duration:.1f}s", flush=True)
            except RuntimeError:
                raise
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                append_jsonl(OUT / "errors.jsonl", {
                    "query_id": query.query_id, "condition": condition,
                    "error": type(exc).__name__, "message": str(exc),
                    "prompt_tokens_preflight": count, "num_ctx": NUM_CTX,
                    "response_time_seconds": time.perf_counter() - started,
                    "response": response,
                })
                failures.append(f"{query.query_id}/{condition}: {exc}")
                print(f"FAILED {query.query_id}/{condition}: {exc}", flush=True)
    if failures or len(completed) != 80:
        raise RuntimeError(f"Experiment incomplete: {len(completed)}/80 finished; errors: {failures}")
    finalize(list(completed.values()), manifest_path)
    print("Completed 80 answer calls; blind review and key created.", flush=True)


if __name__ == "__main__":
    run()
