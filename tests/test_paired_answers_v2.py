import csv
import json

import pytest

from scripts import paired_answers_v2 as experiment


def test_prompt_and_non_thinking_response() -> None:
    content, rendered = experiment.render_prompt("Question?", [])
    assert json.loads(content) == {"question": "Question?", "evidence": []}
    assert " /no_think<|im_end|>" in rendered
    response = {"choices": [{"message": {"content": '{"answer":"yes","citation_ids":[]}'},
                             "finish_reason": "stop"}]}
    assert experiment.parse_response(response) == ("yes", [], "stop")
    response["choices"][0]["message"]["reasoning"] = "unexpected"
    with pytest.raises(ValueError, match="reasoning"):
        experiment.parse_response(response)


def test_resume_rejects_duplicate_and_flagged_rows(tmp_path) -> None:
    path = tmp_path / "answers.jsonl"
    row = {"query_id": "q1", "question": "Question?", "condition": "no_retrieval",
           "prompt_tokens": 10, "prompt_truncated": False}
    experiment.append_jsonl(path, row)
    assert len(experiment.read_completed(path, {"q1": "Question?"})) == 1
    experiment.append_jsonl(path, row)
    with pytest.raises(ValueError, match="duplicate"):
        experiment.read_completed(path, {"q1": "Question?"})
    row["prompt_tokens"] = 7681
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="flagged"):
        experiment.read_completed(path, {"q1": "Question?"})


def test_blind_review_separates_condition_and_validates_citations(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(experiment, "OUT", tmp_path)
    rows = [
        {"query_id": "q1", "question": "Question?", "condition": "no_retrieval",
         "answer": "I don't know.", "citation_ids": [], "retrieved_evidence": []},
        {"query_id": "q1", "question": "Question?", "condition": "with_retrieval",
         "answer": "Answer.", "citation_ids": ["unknown"], "retrieved_evidence": [{"passage_id": "p1"}]},
    ]
    experiment.write_review(rows)
    with (tmp_path / "review.csv").open(encoding="utf-8", newline="") as handle:
        review = list(csv.DictReader(handle))
    with (tmp_path / "review_key.csv").open(encoding="utf-8", newline="") as handle:
        key = {row["review_id"]: row["condition"] for row in csv.DictReader(handle)}
    assert all("condition" not in row for row in review)
    by_condition = {key[row["review_id"]]: row for row in review}
    assert by_condition["no_retrieval"]["abstained"] == "true"
    assert by_condition["no_retrieval"]["citation_ids_valid"] == "true"
    assert by_condition["with_retrieval"]["citation_ids_valid"] == "false"


def test_abstention_heuristic_does_not_confuse_factual_cannot_with_abstaining() -> None:
    assert experiment.is_abstention("I cannot answer from the supplied evidence.")
    assert experiment.is_abstention("There is insufficient evidence to determine the cause.")
    assert not experiment.is_abstention("The scrollbar cannot be made any smaller.")
