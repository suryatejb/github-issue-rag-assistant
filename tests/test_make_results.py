import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

import pytest

from PIL import Image

from scripts.make_results import CHUNKED, RAW, ROOT, build


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    if not (ROOT / RAW / "snapshot_manifest.json").is_file() or not (ROOT / CHUNKED / "snapshot_manifest.json").is_file():
        pytest.skip("Frozen snapshot manifests are not available")
    output = tmp_path_factory.mktemp("results-package") / "package"
    build(ROOT, output)
    return output


def test_package_recomputes_saved_judgments(package):
    evaluation = ROOT / "evaluation"
    queries = [json.loads(line) for line in (evaluation / "textual_1000_v2_queries.jsonl").read_text(encoding="utf-8").splitlines()]
    near = {q["query_id"] for q in queries if q["near_miss"]}
    ranks = read_csv(evaluation / "results_v2" / "per_question_results.csv")
    ideals = defaultdict(list)
    for label, name in (("A", "textual_1000_v2_ai_judgments.csv"), ("B", "textual_1000_v2_judgments_secondjudge_override.csv")):
        for row in read_csv(evaluation / name):
            ideals[label, row["query_id"]].append(int(row["relevance"]))
    totals = defaultdict(list)
    near_totals = defaultdict(list)
    def dcg(grades):
        return sum((2**grade - 1) / math.log2(index + 2) for index, grade in enumerate(grades))
    for row in ranks:
        grades = [int(g) for g in row["top5_grades"].split(";")]
        key = row["judgment_set"], row["mode"]
        if row["query_id"] in near:
            near_totals[key].append(sum(g > 0 for g in grades) / 5)
        else:
            ideal = dcg(sorted(ideals[row["judgment_set"], row["query_id"]], reverse=True)[:5])
            totals[key].append((sum(g > 0 for g in grades) / 5, dcg(grades) / ideal if ideal else 0, float(2 in grades)))
    for row in read_csv(package / "retrieval_metrics.csv"):
        values = totals[row["judgment_set"], row["mode"]]
        assert float(row["precision_at_5"]) == pytest.approx(sum(v[0] for v in values) / len(values), abs=0.00005)
        assert float(row["ndcg_at_5"]) == pytest.approx(sum(v[1] for v in values) / len(values), abs=0.00005)
        assert float(row["success_at_5"]) == pytest.approx(sum(v[2] for v in values) / len(values), abs=0.00005)
    for row in read_csv(package / "near_miss_precision.csv"):
        values = near_totals[row["judgment_set"], row["mode"]]
        assert float(row["precision_at_5"]) == pytest.approx(sum(values) / len(values), abs=0.00005)
    intervals = read_csv(package / "retrieval_intervals.csv")
    for row in intervals:
        index = {"precision_at_5": 0, "ndcg_at_5": 1, "success_at_5": 2}[row["metric"]]
        values = totals[row["judgment_set"], row["mode"]]
        assert float(row["mean"]) == pytest.approx(sum(v[index] for v in values) / len(values), abs=0.000001)
        assert float(row["ci_95_low"]) <= float(row["mean"]) <= float(row["ci_95_high"])
    by_query = {}
    for row in ranks:
        if row["judgment_set"] != "A" or row["query_id"] in near or row["mode"] not in ("bm25", "hybrid"):
            continue
        grades = [int(g) for g in row["top5_grades"].split(";")]
        ideal = dcg(sorted(ideals["A", row["query_id"]], reverse=True)[:5])
        by_query[row["query_id"], row["mode"]] = dcg(grades) / ideal if ideal else 0
    ids = sorted(q["query_id"] for q in queries if q["query_id"] not in near)
    differences = [by_query[q, "hybrid"] - by_query[q, "bm25"] for q in ids]
    paired = next(r for r in read_csv(package / "paired_bootstrap.csv")
                  if r["judgment_set"] == "A" and r["metric"] == "ndcg_at_5" and r["contrast"] == "hybrid - bm25")
    rng = random.Random(int(paired["seed"]))
    samples = sorted(sum(differences[rng.randrange(len(ids))] for _ in ids) / len(ids)
                     for _ in range(int(paired["resamples"])))
    for field, probability in (("ci_95_low", .025), ("ci_95_high", .975)):
        position = probability * (len(samples) - 1)
        lower = math.floor(position)
        expected = samples[lower] + (samples[math.ceil(position)] - samples[lower]) * (position - lower)
        assert float(paired[field]) == pytest.approx(expected, abs=0.000001)

    key = {r["review_id"]: r for r in read_csv(evaluation / "results_v2" / "answers" / "review_key.csv")}
    outcomes = defaultdict(Counter)
    for judge, paths in (
        ("Claude", [evaluation / "textual_1000_v2_answer_review_claude_filled.csv"]),
        ("GPT-6.1 Terra", [evaluation / f"judge2_answers_part{i}.csv" for i in range(1, 5)]),
    ):
        for path in paths:
            for row in read_csv(path):
                group = (judge, "near_miss" if row["query_id"] in near else "answerable", key[row["review_id"]]["condition"])
                outcomes[group][row["answer_correct"]] += 1
    for row in read_csv(package / "answer_outcomes.csv"):
        counts = outcomes[row["judge"], row["stratum"], row["condition"]]
        assert {k: int(row[k]) for k in ("yes", "partial", "no")} == {k: counts[k] for k in ("yes", "partial", "no")}

    first = {(r["query_id"], r["issue_number"]): r for r in read_csv(evaluation / "textual_1000_v2_ai_judgments.csv")}
    second = [r for part in (1, 2) for r in read_csv(evaluation / f"judge2_part{part}.csv")]
    expected = Counter((first[r["query_id"], r["issue_number"]]["relevance"], r["relevance"]) for r in second)
    actual = {(r["claude"], r["gpt"]): int(r["count"]) for r in read_csv(package / "judge_confusion.csv") if r["domain"] == "relevance"}
    assert all(actual[a, b] == expected[a, b] for a in ("0", "1", "2") for b in ("0", "1", "2"))
    report = read_csv(package / "agreement_report_comparison.csv")[0]
    answer_judgments = read_csv(evaluation / "textual_1000_v2_answer_review_claude_filled.csv")
    by_id = {r["review_id"]: r["answer_correct"] for r in answer_judgments}
    pairs = [(by_id[r["review_id"]], r["answer_correct"]) for i in range(1, 5)
             for r in read_csv(evaluation / f"judge2_answers_part{i}.csv")]
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    first_counts, second_counts = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = sum(first_counts[g] * second_counts[g] for g in first_counts.keys() | second_counts.keys()) / n**2
    assert float(report["recomputed"]) == pytest.approx((observed - chance) / (1 - chance), abs=0.000001)
    assert report["match_at_reported_precision"] == str(
        f"{float(report['recorded']):.2f}" == f"{float(report['recomputed']):.2f}"
    ).lower()
    raw_answers = {(row["query_id"], row["condition"]): row["answer"] for row in (
        json.loads(line) for line in (evaluation / "results_v2" / "answers" / "answers.jsonl").read_text(encoding="utf-8").splitlines()
    )}
    raw_ranks = {(r["judgment_set"], r["query_id"], r["mode"]): r for r in ranks}
    for row in read_csv(package / "per_question.csv"):
        for condition in ("no_retrieval", "with_retrieval"):
            assert row[condition + "_answer"] == raw_answers[row["query_id"], condition]
        for name in ("A", "B"):
            for mode in ("bm25", "semantic", "hybrid"):
                assert row[f"{name}_{mode}_grades"] == raw_ranks[name, row["query_id"], mode]["top5_grades"]


def test_package_has_all_tables_figures_and_hashes(package):
    tables = {"setup_facts.csv", "retrieval_metrics.csv", "retrieval_intervals.csv", "paired_bootstrap.csv",
              "near_miss_precision.csv", "answer_outcomes.csv", "citation_support.csv", "judge_agreement.csv",
              "judge_confusion.csv", "agreement_report_comparison.csv", "per_question.csv"}
    figures = {"retrieval_metrics", "answer_correctness", "near_miss_behaviour", "judge_confusion"}
    required = tables | {name + suffix for name in figures for suffix in (".svg", ".png")} | {"results.md", "manifest.json"}
    assert required == {p.name for p in package.iterdir()}
    saved = ROOT / "evaluation" / "results_v2" / "package"
    assert saved.is_dir()
    assert required == {p.name for p in saved.iterdir()}
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    saved_manifest = json.loads((saved / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["outputs_sha256"]) == required - {"manifest.json"}
    assert set(saved_manifest["outputs_sha256"]) == required - {"manifest.json"}
    for name, digest in manifest["outputs_sha256"].items():
        assert hashlib.sha256((package / name).read_bytes()).hexdigest() == digest
        assert hashlib.sha256((saved / name).read_bytes()).hexdigest() == saved_manifest["outputs_sha256"][name]
        if not name.endswith(".png"):
            assert saved_manifest["outputs_sha256"][name] == digest
    for name, digest in manifest["inputs_sha256"].items():
        assert hashlib.sha256((ROOT / Path(name)).read_bytes()).hexdigest() == digest
    for name in figures:
        assert ElementTree.parse(package / (name + ".svg")).getroot().tag.endswith("svg")
        with Image.open(package / (name + ".png")) as image:
            image.verify()
    narrative = (package / "results.md").read_text(encoding="utf-8")
    for name in tables:
        assert f"(./{name})" in narrative


def test_package_does_not_overwrite_existing_files(tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    marker = output / "results.md"
    marker.write_text("existing", encoding="utf-8")
    with pytest.raises(FileExistsError):
        build(ROOT, output)
    assert marker.read_text(encoding="utf-8") == "existing"


def test_package_is_reproducible(package, tmp_path):
    duplicate = tmp_path / "duplicate"
    build(ROOT, duplicate)
    for path in package.iterdir():
        assert path.read_bytes() == (duplicate / path.name).read_bytes()
