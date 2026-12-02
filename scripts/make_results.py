from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
EVAL = Path("evaluation")
RESULTS = EVAL / "results_v2"
RAW = Path("data/snapshots/Textualize_textual/20261130T221009.709454Z")
CHUNKED = Path("data/derived_snapshots/Textualize_textual/20261130T221009.709454Z-minilm-l6-v2-255")
MODES = ("bm25", "semantic", "hybrid")
COLORS = {"bm25": "#337ab7", "semantic": "#d47b22", "hybrid": "#3c8d55"}
CONDITIONS = ("no_retrieval", "with_retrieval")
JUDGES = ("Claude", "GPT-6.1 Terra")
GRADES = ("yes", "partial", "no", "na")


class Inputs:
    def __init__(self, root: Path):
        self.root = root
        self.hashes: dict[str, str] = {}

    def read(self, path: Path) -> bytes:
        data = (self.root / path).read_bytes()
        self.hashes[path.as_posix()] = hashlib.sha256(data).hexdigest()
        return data

    def json(self, path: Path):
        return json.loads(self.read(path))

    def csv(self, path: Path):
        return list(csv.DictReader(io.StringIO(self.read(path).decode("utf-8-sig"), newline="")))

    def jsonl(self, path: Path):
        return [json.loads(line) for line in self.read(path).decode("utf-8-sig").splitlines() if line.strip()]

    def verify(self, path: Path, expected: str):
        actual = hashlib.sha256(self.read(path)).hexdigest()
        if actual != expected:
            raise ValueError(f"Hash mismatch for {path}: expected {expected}, got {actual}")


def keyed(rows, key, label):
    result = {}
    for row in rows:
        k = key(row)
        if k in result:
            raise ValueError(f"Duplicate {label}: {k}")
        result[k] = row
    return result


def dcg(grades):
    return sum((2**grade - 1) / math.log2(index + 2) for index, grade in enumerate(grades))


def percentile(values, fraction):
    values = sorted(values)
    position = fraction * (len(values) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def agreement(pairs):
    n = len(pairs)
    if not n:
        raise ValueError("No matching judgments for agreement")
    first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    observed = sum(a == b for a, b in pairs) / n
    expected = sum(first[k] * second[k] for k in first.keys() | second.keys()) / n**2
    kappa = (observed - expected) / (1 - expected) if expected != 1 else None
    return n, observed, kappa


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"Cannot write empty table: {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def table_data(inputs):
    queries = keyed(inputs.jsonl(EVAL / "textual_1000_v2_queries.jsonl"), lambda r: r["query_id"], "query")
    raw = inputs.json(RAW / "snapshot_manifest.json")
    chunk = inputs.json(CHUNKED / "snapshot_manifest.json")
    index = inputs.json(EVAL / "textual_1000_v2_index_manifest.json")
    prov = inputs.json(RESULTS / "provenance.json")
    answer_prov = inputs.json(RESULTS / "answers" / "provenance.json")
    v2 = inputs.json(EVAL / "textual_1000_v2_provenance.json")
    answer_agreement_report = inputs.read(EVAL / "textual_1000_v2_answer_judge_agreement.md").decode("utf-8")
    inputs.read(EVAL / "textual_1000_v2_judge_agreement.md")
    metric_rows = inputs.csv(RESULTS / "answerable_metrics.csv")
    bootstrap_rows = inputs.csv(RESULTS / "paired_bootstrap.csv")
    near_rows = inputs.csv(RESULTS / "near_miss_precision.csv")
    ranks = inputs.csv(RESULTS / "per_question_results.csv")
    source_answers = keyed(inputs.jsonl(RESULTS / "answers" / "answers.jsonl"),
                           lambda r: (r["query_id"], r["condition"]), "answer")
    answer_key = keyed(inputs.csv(RESULTS / "answers" / "review_key.csv"), lambda r: r["review_id"], "review key")
    review = keyed(inputs.csv(RESULTS / "answers" / "review.csv"), lambda r: r["review_id"], "review")
    primary = keyed(inputs.csv(EVAL / "textual_1000_v2_answer_review_claude_filled.csv"),
                    lambda r: r["review_id"], "primary answer judgment")
    secondary = keyed([r for part in range(1, 5) for r in inputs.csv(EVAL / f"judge2_answers_part{part}.csv")],
                      lambda r: r["review_id"], "second answer judgment")
    judgments = {}
    for name, file in (("A", "textual_1000_v2_ai_judgments.csv"),
                       ("B", "textual_1000_v2_judgments_secondjudge_override.csv")):
        judgments[name] = keyed(inputs.csv(EVAL / file), lambda r: (r["query_id"], r["issue_number"]), name)
    second_rel = keyed([r for part in (1, 2) for r in inputs.csv(EVAL / f"judge2_part{part}.csv")],
                       lambda r: (r["query_id"], r["issue_number"]), "second relevance judgment")
    pool = inputs.csv(EVAL / "textual_1000_v2_pool.csv")

    if not (set(review) == set(primary) == set(secondary) == set(answer_key)):
        raise ValueError("Answer review and judgment IDs differ")
    if set(judgments["A"]) != set(judgments["B"]) or set(second_rel) - set(judgments["A"]):
        raise ValueError("Relevance judgment coverage differs")
    if {(r["query_id"], r["condition"]) for r in answer_key.values()} != {
        (qid, condition) for qid in queries for condition in CONDITIONS
    }:
        raise ValueError("Review key does not cover every question and condition exactly once")
    pool_keys = {(r["query_id"], r["issue_number"]) for r in pool}
    if len(pool_keys) != len(pool) or pool_keys != set(judgments["A"]):
        raise ValueError("Pool and primary judgment pairs differ")

    checks = [
        (EVAL / v2["query_file"], v2["query_sha256"]),
        (EVAL / "textual_1000_v2_pool.csv", v2["pool_sha256"]),
        (EVAL / v2["index_manifest_file"], v2["index_manifest_sha256"]),
        (CHUNKED / "snapshot_manifest.json", v2["snapshot_manifest_sha256"]),
        (RAW / "snapshot_manifest.json", chunk["source_manifest_sha256"]),
        (EVAL / "textual_1000_v2_ai_judgments.csv", prov["sha256"]["judgments_A"]),
        (EVAL / "textual_1000_v2_judgments_secondjudge_override.csv", prov["sha256"]["judgments_B"]),
        (EVAL / "textual_1000_v2_provenance.json", answer_prov["configuration"]["input_sha256"]["reference_provenance"]),
    ]
    checks.extend((RESULTS / name, digest) for name, digest in prov["output_sha256"].items()
                  if name in {"answerable_metrics.csv", "near_miss_precision.csv", "paired_bootstrap.csv", "per_question_results.csv"})
    checks.extend((RESULTS / "answers" / name, digest) for name, digest in answer_prov["output_sha256"].items())
    for path, digest in checks:
        inputs.verify(path, digest)

    ranked = keyed(ranks, lambda r: (r["judgment_set"], r["query_id"], r["mode"]), "ranked result")
    grades_by_query = defaultdict(list)
    for name, rows in judgments.items():
        for (qid, _), row in rows.items():
            grades_by_query[name, qid].append(int(row["relevance"]))
    per_query_metrics = {}
    for (name, qid, mode), row in ranked.items():
        issues = row["top5_issue_numbers"].split(";")
        grades = [int(g) for g in row["top5_grades"].split(";")]
        if len(issues) != 5 or len(grades) != 5:
            raise ValueError(f"Expected five ranked issues: {name}/{qid}/{mode}")
        if grades != [int(judgments[name][qid, issue]["relevance"]) for issue in issues]:
            raise ValueError(f"Saved grades disagree with judgments: {name}/{qid}/{mode}")
        ideal = dcg(sorted(grades_by_query[name, qid], reverse=True)[:5])
        per_query_metrics[name, qid, mode] = {
            "precision_at_5": sum(g > 0 for g in grades) / 5,
            "ndcg_at_5": dcg(grades) / ideal if ideal else 0,
            "success_at_5": float(2 in grades),
        }

    answerable = sorted(q for q, row in queries.items() if not row["near_miss"])
    near = sorted(q for q, row in queries.items() if row["near_miss"])
    for row in metric_rows:
        for metric in ("precision_at_5", "ndcg_at_5", "success_at_5"):
            mean = sum(per_query_metrics[row["judgment_set"], q, row["mode"]][metric] for q in answerable) / len(answerable)
            if abs(mean - float(row[metric])) > 0.000051:
                raise ValueError(f"Stored aggregate disagrees with grades: {row['judgment_set']}/{row['mode']}/{metric}")
    for row in near_rows:
        mean = sum(per_query_metrics[row["judgment_set"], q, row["mode"]]["precision_at_5"] for q in near) / len(near)
        if abs(mean - float(row["precision_at_5"])) > 0.000051:
            raise ValueError(f"Stored near-miss precision disagrees: {row}")
    randomizer = random.Random(prov["settings"]["bootstrap_seed"])
    samples = [[randomizer.randrange(len(answerable)) for _ in answerable]
               for _ in range(prov["settings"]["bootstrap_resamples"])]
    computed_bootstrap = []
    for row in bootstrap_rows:
        first_mode, second_mode = row["contrast"].split(" - ")
        metric, name = row["metric"], row["judgment_set"]
        differences = [per_query_metrics[name, q, first_mode][metric] -
                       per_query_metrics[name, q, second_mode][metric] for q in answerable]
        means = [sum(differences[i] for i in sample) / len(sample) for sample in samples]
        computed = {**row, "mean_difference": f"{sum(differences) / len(differences):.6f}",
                    "ci_95_low": f"{percentile(means, .025):.6f}",
                    "ci_95_high": f"{percentile(means, .975):.6f}"}
        if computed != row:
            raise ValueError(f"Stored paired bootstrap disagrees with recomputation: {row} vs {computed}")
        if int(row["resamples"]) != len(samples) or int(row["seed"]) != prov["settings"]["bootstrap_seed"]:
            raise ValueError(f"Stored bootstrap settings disagree with provenance: {row}")
        computed_bootstrap.append(computed)
    interval_rows = []
    for name in ("A", "B"):
        for mode in MODES:
            for metric in ("precision_at_5", "ndcg_at_5", "success_at_5"):
                values = [per_query_metrics[name, q, mode][metric] for q in answerable]
                means = [sum(values[i] for i in sample) / len(sample) for sample in samples]
                interval_rows.append({
                    "judgment_set": name, "mode": mode, "metric": metric,
                    "mean": f"{sum(values) / len(values):.6f}",
                    "ci_95_low": f"{percentile(means, .025):.6f}",
                    "ci_95_high": f"{percentile(means, .975):.6f}",
                    "resamples": len(samples), "seed": prov["settings"]["bootstrap_seed"],
                })

    setup = [
        {"fact": "repository", "value": raw["repository"], "source": (RAW / "snapshot_manifest.json").as_posix()},
        {"fact": "collected_at_utc", "value": raw["collected_at_utc"], "source": (RAW / "snapshot_manifest.json").as_posix()},
        *[{"fact": f"raw_{k}", "value": raw[k], "source": (RAW / "snapshot_manifest.json").as_posix()}
          for k in ("issue_count", "comment_count", "passage_count")],
        *[{"fact": f"chunked_{k}", "value": chunk[k], "source": (CHUNKED / "snapshot_manifest.json").as_posix()}
          for k in ("passage_count", "split_passage_count", "max_tokens", "derived_at_utc")],
        *[{"fact": k, "value": index[k], "source": (EVAL / "textual_1000_v2_index_manifest.json").as_posix()}
          for k in ("model_name", "model_revision")],
        *[{"fact": k, "value": v2["search"][k], "source": (EVAL / "textual_1000_v2_provenance.json").as_posix()}
          for k in ("top_k", "passage_candidates", "hybrid_rrf_constant")],
        *[{"fact": k, "value": answer_prov["configuration"][k], "source": (RESULTS / "answers/provenance.json").as_posix()}
          for k in ("base_model", "model", "prompt_version", "num_ctx", "thinking", "retrieval_mode", "top_k_chunks")],
        {"fact": "temperature", "value": answer_prov["configuration"]["sampling"]["temperature"],
         "source": (RESULTS / "answers/provenance.json").as_posix()},
        {"fact": "answerable_queries", "value": len(answerable), "source": (EVAL / "textual_1000_v2_queries.jsonl").as_posix()},
        {"fact": "near_miss_queries", "value": len(near), "source": (EVAL / "textual_1000_v2_queries.jsonl").as_posix()},
        {"fact": "pool_pairs", "value": len(pool), "source": (EVAL / "textual_1000_v2_pool.csv").as_posix()},
    ]

    joined = []
    for rid, key in answer_key.items():
        qid, condition = key["query_id"], key["condition"]
        if condition not in CONDITIONS or qid not in queries:
            raise ValueError(f"Invalid review key: {rid}")
        for source in (review[rid], primary[rid], secondary[rid]):
            if source["query_id"] != qid or source["answer"] != source_answers[qid, condition]["answer"]:
                raise ValueError(f"Answer mismatch: {rid}")
            if source["citation_ids"] != review[rid]["citation_ids"] or source["citation_ids_valid"] != review[rid]["citation_ids_valid"]:
                raise ValueError(f"Citation metadata mismatch: {rid}")
        for name, source in zip(JUDGES, (primary[rid], secondary[rid])):
            for field in ("answer_correct", "answer_supported", "citations_supported", "appropriate_abstention"):
                if source[field] not in GRADES or (field == "answer_correct" and source[field] == "na"):
                    raise ValueError(f"Invalid {field} for {rid}: {source[field]}")
            joined.append({"review_id": rid, "query_id": qid, "condition": condition, "judge": name,
                           "stratum": "near_miss" if queries[qid]["near_miss"] else "answerable", **{
                               k: source[k] for k in ("answer_correct", "answer_supported", "citations_supported",
                                                      "appropriate_abstention", "citation_ids_valid")}})
    if len(source_answers) != len(queries) * len(CONDITIONS) or len(answer_key) != len(source_answers):
        raise ValueError("Paired answer coverage is incomplete")

    outcomes, citations = [], []
    for judge in JUDGES:
        for stratum in ("answerable", "near_miss"):
            for condition in CONDITIONS:
                selected = [r for r in joined if r["judge"] == judge and r["stratum"] == stratum and r["condition"] == condition]
                expected = len(near if stratum == "near_miss" else answerable)
                if len(selected) != expected:
                    raise ValueError(f"Answer coverage missing: {judge}/{stratum}/{condition}")
                counts = Counter(r["answer_correct"] for r in selected)
                outcomes.append({"judge": judge, "stratum": stratum, "condition": condition,
                                 "yes": counts["yes"], "partial": counts["partial"], "no": counts["no"], "total": len(selected)})
                counts = Counter(r["citations_supported"] for r in selected)
                citations.append({"judge": judge, "stratum": stratum, "condition": condition,
                                  **{g: counts[g] for g in GRADES}, "total": len(selected),
                                  "citation_ids_valid": sum(r["citation_ids_valid"].lower() == "true" for r in selected)})

    relevance_pairs = [(judgments["A"][key]["relevance"], row["relevance"]) for key, row in second_rel.items()]
    answer_pairs = [(primary[k]["answer_correct"], secondary[k]["answer_correct"]) for k in primary]
    confusion = []
    for label, pairs, values in (("relevance", relevance_pairs, ("0", "1", "2")),
                                 ("answer_correct", answer_pairs, ("yes", "partial", "no"))):
        counts = Counter(pairs)
        confusion.extend({"domain": label, "claude": a, "gpt": b, "count": counts[a, b]}
                         for a in values for b in values)
    agreements = []
    for label, pairs in (("relevance", relevance_pairs),
                         ("relevant_vs_not", [(str(a != "0"), str(b != "0")) for a, b in relevance_pairs]),
                         *[(field, [(primary[k][field], secondary[k][field]) for k in primary])
                           for field in ("answer_correct", "answer_supported", "citations_supported", "appropriate_abstention")]):
        n, proportion, kappa = agreement(pairs)
        agreements.append({"measure": label, "count": n, "exact_matches": sum(a == b for a, b in pairs),
                           "agreement": f"{proportion:.6f}", "kappa": "" if kappa is None else f"{kappa:.6f}"})
    reported_match = re.search(r"\|\s*answer_correct[^|]*\|\s*[^|]*kappa\s+([0-9.]+)", answer_agreement_report)
    if not reported_match:
        raise ValueError("Cannot locate recorded answer correctness kappa")
    reported = float(reported_match.group(1))
    recomputed = float(next(r["kappa"] for r in agreements if r["measure"] == "answer_correct"))
    discrepancy = [{"source": (EVAL / "textual_1000_v2_answer_judge_agreement.md").as_posix(),
                    "measure": "answer_correct_kappa", "recorded": f"{reported:.2f}",
                    "recomputed": f"{recomputed:.6f}", "recomputed_rounded_2dp": f"{recomputed:.2f}",
                    "match_at_reported_precision": str(f"{reported:.2f}" == f"{recomputed:.2f}").lower()}]

    questions = []
    for qid, q in sorted(queries.items()):
        row = {"query_id": qid, "stratum": "near_miss" if q["near_miss"] else "answerable", "question": q["question"]}
        for name in ("A", "B"):
            for mode in MODES:
                result = ranked[name, qid, mode]
                row[f"{name}_{mode}_issues"] = result["top5_issue_numbers"]
                row[f"{name}_{mode}_grades"] = result["top5_grades"]
        for condition in CONDITIONS:
            row[condition + "_answer"] = source_answers[qid, condition]["answer"]
        questions.append(row)

    return {"setup_facts.csv": setup, "retrieval_metrics.csv": metric_rows,
            "retrieval_intervals.csv": interval_rows, "paired_bootstrap.csv": computed_bootstrap,
            "near_miss_precision.csv": near_rows, "answer_outcomes.csv": outcomes,
            "citation_support.csv": citations, "judge_agreement.csv": agreements,
            "judge_confusion.csv": confusion, "agreement_report_comparison.csv": discrepancy,
            "per_question.csv": questions}


class Figure:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.image = Image.new("RGB", (width, height), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.font = ImageFont.load_default(size=15)
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                    f'<rect width="{width}" height="{height}" fill="white"/>']

    def rect(self, x, y, w, h, color, outline=None):
        self.draw.rectangle((x, y, x + w, y + h), fill=color, outline=outline)
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" stroke="{outline or color}"/>')

    def line(self, x1, y1, x2, y2, color="#333333", width=1):
        self.draw.line((x1, y1, x2, y2), fill=color, width=width)
        self.svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    def text(self, x, y, text, color="#222222"):
        self.draw.text((x, y), str(text), fill=color, font=self.font)
        self.svg.append(f'<text x="{x}" y="{y + 15}" font-family="sans-serif" font-size="15" fill="{color}">{html.escape(str(text))}</text>')

    def save(self, output, name):
        (output / (name + ".svg")).write_text("\n".join(self.svg + ["</svg>"]) + "\n", encoding="utf-8", newline="\n")
        self.image.save(output / (name + ".png"), format="PNG")


def figures(tables, output):
    intervals = tables["retrieval_intervals.csv"]
    fig = Figure(1600, 620)
    fig.text(20, 15, "Answerable retrieval metrics by mode (95% bootstrap intervals)")
    for panel, metric in enumerate(("precision_at_5", "ndcg_at_5", "success_at_5")):
        left, top = 170 + panel * 490, 70
        fig.text(left, top - 25, metric.replace("_at_5", "@5"))
        for tick in range(6):
            x = left + tick * 60
            fig.line(x, top, x, top + 460, "#dddddd")
            fig.text(x - 10, top + 470, f"{tick / 5:.1f}")
        for i, row in enumerate(r for r in intervals if r["metric"] == metric):
            y = top + 36 + i * 70
            fig.text(left - 145, y - 10, f"{row['judgment_set']} {row['mode']}")
            color = COLORS[row["mode"]]
            lo, hi, mean = (left + int(float(row[k]) * 300) for k in ("ci_95_low", "ci_95_high", "mean"))
            fig.line(lo, y, hi, y, color, 3)
            fig.line(lo, y - 5, lo, y + 5, color, 2)
            fig.line(hi, y - 5, hi, y + 5, color, 2)
            fig.rect(mean - 4, y - 4, 8, 8, color)
    fig.text(530, 585, "Metric value (higher is better); points are means")
    fig.save(output, "retrieval_metrics")

    for stratum, filename, title in (
        ("answerable", "answer_correctness", "Answerable questions: correctness labels by condition and judge"),
        ("near_miss", "near_miss_behaviour", "Near-miss questions: correctness labels by condition and judge"),
    ):
        fig = Figure(1000, 450)
        fig.text(20, 15, title)
        rows = [r for r in tables["answer_outcomes.csv"] if r["stratum"] == stratum]
        maximum = max(r["total"] for r in rows)
        fig.text(20, 45, "Questions")
        for i, row in enumerate(rows):
            x = 130 + i * 210
            fig.text(x - 25, 395, ("Claude" if row["judge"] == "Claude" else "GPT") + " / " +
                     ("no retrieval" if row["condition"] == "no_retrieval" else "retrieval"))
            bottom = 360
            for grade, color in (("yes", "#3c8d55"), ("partial", "#d47b22"), ("no", "#b94a48")):
                count = row[grade]
                height = round(count / maximum * 270)
                if height:
                    fig.rect(x, bottom - height, 110, height, color)
                    if height < 20:
                        fig.text(x + 115, bottom - height - 3, str(count), color)
                    else:
                        fig.text(x + 45, bottom - height + height // 2 - 8, str(count), "#ffffff")
                bottom -= height
        for tick in range(0, maximum + 1, max(1, maximum // 5)):
            y = 360 - round(tick / maximum * 270)
            fig.text(45, y - 8, str(tick))
            fig.line(85, y, 95, y)
        for i, (grade, color) in enumerate((("yes", "#3c8d55"), ("partial", "#d47b22"), ("no", "#b94a48"))):
            fig.rect(680 + i * 100, 50, 16, 16, color)
            fig.text(700 + i * 100, 49, grade)
        fig.save(output, filename)

    fig = Figure(1020, 400)
    fig.text(20, 15, "Judge confusion tables (rows: Claude; columns: GPT-6.1 Terra)")
    for panel, (domain, values) in enumerate((("relevance", ("0", "1", "2")), ("answer_correct", ("yes", "partial", "no")))):
        left, top = 110 + panel * 480, 100
        fig.text(left, 55, domain)
        counts = {(r["claude"], r["gpt"]): r["count"] for r in tables["judge_confusion.csv"] if r["domain"] == domain}
        largest = max(counts.values())
        for j, value in enumerate(values):
            fig.text(left + j * 100 + 20, top - 30, value)
        for i, a in enumerate(values):
            fig.text(left - 60, top + i * 70 + 20, a)
            for j, b in enumerate(values):
                intensity = int(245 - 120 * counts[a, b] / largest)
                color = f"#{intensity:02x}{intensity:02x}ff"
                fig.rect(left + j * 100, top + i * 70, 95, 65, color, "#ffffff")
                fig.text(left + j * 100 + 35, top + i * 70 + 20, counts[a, b])
    fig.save(output, "judge_confusion")


def narrative(tables):
    metrics = tables["retrieval_metrics.csv"]
    outcomes = tables["answer_outcomes.csv"]
    agreement_rows = tables["judge_agreement.csv"]
    def metric(name, mode):
        return next(r for r in metrics if r["judgment_set"] == name and r["mode"] == mode)
    def outcome(judge, stratum, condition):
        return next(r for r in outcomes if r["judge"] == judge and r["stratum"] == stratum and r["condition"] == condition)
    a_baseline = outcome("Claude", "answerable", "no_retrieval")
    a_retrieval = outcome("Claude", "answerable", "with_retrieval")
    g_baseline = outcome("GPT-6.1 Terra", "answerable", "no_retrieval")
    g_retrieval = outcome("GPT-6.1 Terra", "answerable", "with_retrieval")
    comparison = tables["agreement_report_comparison.csv"][0]
    sections = [
        ("Setup", "setup_facts.csv", f"The saved input contains {next(r['value'] for r in tables['setup_facts.csv'] if r['fact'] == 'pool_pairs')} pooled pairs."),
        ("Retrieval metrics", "retrieval_metrics.csv", f"Set A nDCG is {metric('A', 'bm25')['ndcg_at_5']} for BM25, {metric('A', 'semantic')['ndcg_at_5']} for semantic, and {metric('A', 'hybrid')['ndcg_at_5']} for hybrid."),
        ("Retrieval intervals", "retrieval_intervals.csv", "Intervals are percentile bootstrap intervals for individual modes; resampling is paired across modes."),
        ("Paired bootstrap", "paired_bootstrap.csv", "Paired differences and intervals were recomputed from saved grades and checked against the saved bootstrap table."),
        ("Near-miss precision", "near_miss_precision.csv", "Near-miss retrieval is summarized using precision only."),
        ("Answer outcomes", "answer_outcomes.csv", f"On answerable questions Claude judged {a_baseline['yes']} baseline and {a_retrieval['yes']} retrieval answers fully correct; GPT judged {g_baseline['yes']} and {g_retrieval['yes']}, respectively."),
        ("Citation support", "citation_support.csv", "Citation support is a judgment, distinct from citation ID validity."),
        ("Judge agreement", "judge_agreement.csv", f"Exact relevance agreement was {next(r['exact_matches'] for r in agreement_rows if r['measure'] == 'relevance')} of {next(r['count'] for r in agreement_rows if r['measure'] == 'relevance')} reviewed pairs."),
        ("Judge confusion", "judge_confusion.csv", "Confusion counts compare the two AI judges."),
        ("Recorded agreement comparison", "agreement_report_comparison.csv", f"The answer-correctness kappa is recorded as {comparison['recorded']}, but recomputes to {comparison['recomputed']} from the judgment rows."),
        ("Per-question results", "per_question.csv", "The table combines saved ordered issue grades and paired answers."),
    ]
    text = ["# Results package", "", "Saved labels are AI-generated. The user reports independent human agreement with Claude, but individual human review records were not supplied.", ""]
    for title, source, sentence in sections:
        text.extend([f"## {title}", "", f"{sentence} Source: [{source}](./{source}).", ""])
    for title, file, source in (
        ("Retrieval figure", "retrieval_metrics", "retrieval_intervals.csv"),
        ("Answer correctness figure", "answer_correctness", "answer_outcomes.csv"),
        ("Near-miss behaviour figure", "near_miss_behaviour", "answer_outcomes.csv"),
        ("Judge confusion figure", "judge_confusion", "judge_confusion.csv"),
    ):
        text.extend([f"## {title}", "", f"Source: [{source}](./{source}). Figures: [{file}.svg](./{file}.svg), [{file}.png](./{file}.png).", ""])
    return "\n".join(text)


def build(root: Path, output: Path):
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output}")
    inputs = Inputs(root)
    tables = table_data(inputs)
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        write_csv(output / name, rows)
    figures(tables, output)
    (output / "results.md").write_text(narrative(tables), encoding="utf-8", newline="\n")
    outputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir()) if p.is_file()}
    manifest = {"inputs_sha256": dict(sorted(inputs.hashes.items())), "outputs_sha256": outputs}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Build a results package from saved evaluation files")
    parser.add_argument("--output", type=Path, default=ROOT / RESULTS / "package",
                        help="new or empty output directory (existing results are never overwritten)")
    args = parser.parse_args()
    manifest = build(ROOT, args.output)
    print(f"Wrote {len(manifest['outputs_sha256'])} package outputs and manifest to {args.output}")


if __name__ == "__main__":
    main()
