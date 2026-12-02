import json
import re
from html.parser import HTMLParser

import pytest

from scripts import build_demo


class DemoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.payload = ""
        self.in_payload = False
        self.ignored = False
        self.visible = []
        self.external_assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("id") == "demo-data":
            self.in_payload = True
        if tag in {"script", "style"}:
            self.ignored = True
        if tag in {"script", "img", "link", "iframe"}:
            asset = attrs.get("src") or attrs.get("href")
            if asset and not asset.startswith(("data:", "#")):
                self.external_assets.append(asset)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.in_payload = False
            self.ignored = False

    def handle_data(self, data):
        if self.in_payload:
            self.payload += data
        elif not self.ignored:
            self.visible.append(data)


@pytest.fixture(scope="module")
def page():
    path = build_demo.ROOT / "demo" / "index.html"
    parser = DemoParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser, json.loads(parser.payload)


def test_scoreboard_numbers_match_source_tables(page):
    _, data = page
    assert data["metrics"] == build_demo.read_csv(build_demo.PACKAGE / "retrieval_metrics.csv")
    assert data["outcomes"] == build_demo.read_csv(build_demo.PACKAGE / "answer_outcomes.csv")
    assert data["near_precision"] == build_demo.read_csv(build_demo.PACKAGE / "near_miss_precision.csv")
    facts = {r["fact"]: r["value"] for r in build_demo.read_csv(build_demo.PACKAGE / "setup_facts.csv")}
    assert data["facts"] == facts
    number = re.compile(r"(?<!\d)(?:[+-](?<![A-Za-z0-9][+-]))?\d+(?:\.\d+)?")
    eligible = [*build_demo.PACKAGE.glob("*.csv"), *build_demo.PACKAGE.glob("*.svg"),
                build_demo.REPORT,
                build_demo.RESULTS / "provenance.json",
                build_demo.RESULTS / "answers" / "provenance.json"]
    source_numbers = set(number.findall("\n".join(
        p.read_text(encoding="utf-8-sig") for p in eligible)))
    assert set(number.findall("\n".join(page[0].visible))) <= source_numbers


def test_all_questions_answers_cards_and_citations_match_sources(page):
    _, data = page
    questions = {q["query_id"]: q for q in build_demo.read_csv(build_demo.PACKAGE / "per_question.csv")}
    ranks = {(r["judgment_set"], r["query_id"], r["mode"]): r
             for r in build_demo.read_csv(build_demo.RESULTS / "per_question_results.csv")}
    answers = {(a["query_id"], a["condition"]): a
               for a in build_demo.read_jsonl(build_demo.RESULTS / "answers" / "answers.jsonl")}
    pool = {(r["query_id"], r["issue_number"]): r
            for r in build_demo.read_csv(build_demo.EVAL / "textual_1000_v2_pool.csv")}
    assert len(data["questions"]) == len(questions) == 40
    assert {q["id"] for q in data["questions"]} == set(questions)
    for item in data["questions"]:
        qid = item["id"]
        assert item["question"] == questions[qid]["question"]
        for condition in build_demo.CONDITIONS:
            saved = answers[qid, condition]
            assert item["answers"][condition]["text"] == saved["answer"]
            cited = item["answers"][condition]["citations"]
            assert [c["id"] for c in cited] == saved["citation_ids"]
            evidence = {e["passage_id"]: e["text"] for e in saved["retrieved_evidence"]}
            assert all(c["text"] == evidence[c["id"]] for c in cited)
        for set_name in build_demo.SETS:
            for mode in build_demo.MODES:
                cards = item["cards"][set_name][mode]
                rank = ranks[set_name, qid, mode]
                assert len(cards) == 5
                assert [c["number"] for c in cards] == rank["top5_issue_numbers"].split(";")
                assert [c["grade"] for c in cards] == rank["top5_grades"].split(";")
                for card in cards:
                    source = pool[qid, card["number"]]
                    assert (card["title"], card["state"], card["url"]) == (
                        source["title"], source["state"], source["url"])


def test_featured_stories_satisfy_saved_labels(page):
    _, data = page
    selected = [f["id"] for f in data["features"]]
    assert selected == ["tq10", "tq02", "tq38", "tq18"]
    q = {r["id"]: r for r in data["questions"]}
    key = {r["review_id"]: r for r in build_demo.read_csv(build_demo.RESULTS / "answers" / "review_key.csv")}
    judges = [
        build_demo.read_csv(build_demo.EVAL / "textual_1000_v2_answer_review_claude_filled.csv"),
        [r for part in range(1, 5) for r in build_demo.read_csv(build_demo.EVAL / f"judge2_answers_part{part}.csv")],
    ]
    for rows in judges:
        graded = {(r["query_id"], key[r["review_id"]]["condition"]): r for r in rows}
        assert graded["tq10", "no_retrieval"]["answer_correct"] == "no"
        assert graded["tq10", "with_retrieval"]["answer_correct"] == "yes"
        assert graded["tq38", "with_retrieval"]["answer_correct"] == "no"
        assert graded["tq38", "with_retrieval"]["appropriate_abstention"] == "no"
        assert graded["tq18", "with_retrieval"]["citations_supported"] == "no"
    for set_name in build_demo.SETS:
        assert "2" not in [c["grade"] for c in q["tq02"]["cards"][set_name]["bm25"]]
        assert "2" in [c["grade"] for c in q["tq02"]["cards"][set_name]["hybrid"]]


def test_page_is_self_contained_and_methods_preserved(page):
    parser, data = page
    assert not parser.external_assets
    assert data["methods"] == build_demo.report_section("Evaluation design")
    assert data["limitations"] == build_demo.report_section("Limitations and threats to validity")
    html = (build_demo.ROOT / "demo" / "index.html").read_text(encoding="utf-8")
    for name in ("retrieval_metrics", "answer_correctness", "near_miss_behaviour"):
        figure = (build_demo.PACKAGE / f"{name}.svg").read_text(encoding="utf-8")
        assert figure in html
        assert (build_demo.ROOT / "report" / "figures" / f"{name}.svg").read_text(
            encoding="utf-8") == figure
    assert not re.search(r"\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(", html)
    assert "unavailable answer provider" in html


def test_missing_feature_stops_build(monkeypatch):
    original = build_demo.read_csv

    def without_correct_answers(path):
        rows = original(path)
        if path.name == "textual_1000_v2_answer_review_claude_filled.csv":
            for row in rows:
                row["answer_correct"] = "no"
        return rows

    monkeypatch.setattr(build_demo, "read_csv", without_correct_answers)
    with pytest.raises(ValueError, match="No qualifying featured question: retrieval gain"):
        build_demo.load_data()
