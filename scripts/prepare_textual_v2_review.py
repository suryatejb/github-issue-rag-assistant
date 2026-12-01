from __future__ import annotations

import argparse
import csv
import html
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.evaluate import V2_PROVENANCE, _verify_hash, verify_v2_inputs


SEED_VIEWER_OFFSET = 1
SHEET_FIELDS = [
    "query_id", "question", "issue_number", "title", "viewer_reference",
    "relevance", "supports_answer", "judge", "notes",
]


def allocate_rows(
    rows: list[dict[str, str]], near_miss: dict[str, bool], *, seed: int,
    calibration_count: int, shared_count: int,
) -> dict[str, list[dict[str, str]]]:
    rng = random.Random(seed)
    remaining = sorted(rows, key=lambda row: (row["query_id"], int(row["issue_number"])))

    def sample_stratified(count: int) -> list[dict[str, str]]:
        nonlocal remaining
        groups = {
            flag: [row for row in remaining if near_miss[row["query_id"]] == flag]
            for flag in (False, True)
        }
        if count < 2 or count > len(remaining) or not all(groups.values()):
            raise ValueError("Cannot sample both answerability strata at the requested size")
        target_near = round(count * len(groups[True]) / len(remaining))
        minimum = max(1, count - len(groups[False]))
        maximum = min(len(groups[True]), count - 1)
        if minimum > maximum:
            raise ValueError("Insufficient rows for the requested stratified sample")
        target_near = max(minimum, min(maximum, target_near))
        sampled = rng.sample(groups[True], target_near) + rng.sample(groups[False], count - target_near)
        keys = {(row["query_id"], row["issue_number"]) for row in sampled}
        remaining = [row for row in remaining if (row["query_id"], row["issue_number"]) not in keys]
        return sampled

    calibration = sample_stratified(calibration_count)
    shared = sample_stratified(shared_count)
    rng.shuffle(remaining)
    return {
        "calibration": calibration,
        "shared": shared,
        "a_only": remaining[::2],
        "b_only": remaining[1::2],
    }


def _anchor(row: dict[str, str]) -> str:
    return f"{row['query_id']}-{row['issue_number']}"


def write_sheet(path: Path, rows: list[dict[str, str]], *, seed: int, viewer_name: str) -> None:
    shuffled = list(rows)
    random.Random(seed).shuffle(shuffled)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SHEET_FIELDS)
        writer.writeheader()
        for row in shuffled:
            writer.writerow({
                "query_id": row["query_id"], "question": row["question"],
                "issue_number": row["issue_number"], "title": row["title"],
                "viewer_reference": f"{viewer_name}#{_anchor(row)}",
                "relevance": "", "supports_answer": "", "judge": "", "notes": "",
            })


def render_viewer(
    path: Path, rows: list[dict[str, str]], issues: dict[int, dict[str, Any]],
    comments: dict[int, list[dict[str, Any]]], rubric: str, *, seed: int,
) -> None:
    ordered = list(rows)
    random.Random(seed + SEED_VIEWER_OFFSET).shuffle(ordered)
    escape = html.escape
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Textual v2 frozen-snapshot review</title>
<style>body{font:16px system-ui,sans-serif;max-width:1100px;margin:auto;padding:1rem}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f5f5;padding:1rem}
section{border-bottom:1px solid #bbb;padding:1rem 0}summary{cursor:pointer}
code{overflow-wrap:anywhere} .rubric{background:#eef5ff;padding:1rem}</style></head><body>
<h1>Textual v2 frozen-snapshot review</h1>
<p>Open the matching query/issue entry from your review sheet. All issue and comment text below is from the frozen snapshot, not the live site.</p>
<div class="rubric"><h2>Rubric</h2><pre>""")
        out.write(escape(rubric))
        out.write("</pre></div>\n")
        for row in ordered:
            number = int(row["issue_number"])
            issue = issues[number]
            anchor = _anchor(row)
            out.write(f'<section id="{escape(anchor, quote=True)}"><h2>{escape(row["query_id"])}: '
                      f'issue {number}</h2><p><strong>Question:</strong> {escape(row["question"])}</p>')
            out.write(f'<details><summary>Full issue and {len(comments[number])} comments: '
                      f'{escape(issue["title"])}</summary>')
            out.write(f'<h3>{escape(issue["title"])}</h3><p>State: {escape(issue["state"])}; '
                      f'created: {escape(issue["created_at"])}; updated: {escape(issue["updated_at"])}; '
                      f'closed: {escape(str(issue["closed_at"]))}</p>')
            out.write(f'<p>Repository: {escape(issue["repository"])}; labels: '
                      f'{escape(", ".join(issue["labels"]))}<br>Snapshot source: '
                      f'<code>{escape(issue["html_url"])}</code></p>')
            out.write(f'<h4>Issue body</h4><pre>{escape(issue["body"])}</pre>')
            for comment in comments[number]:
                out.write(f'<h4>Comment {comment["id"]} ({escape(comment["created_at"])}, '
                          f'{escape(comment["author_association"])})</h4>'
                          f'<p><code>{escape(comment["html_url"])}</code></p>'
                          f'<pre>{escape(comment["body"])}</pre>')
            out.write("</details></section>\n")
        out.write("</body></html>\n")


def prepare(
    *, queries_path: Path, pool_path: Path, snapshot_root: Path, rubric_path: Path,
    output_dir: Path, provenance_path: Path = V2_PROVENANCE,
) -> dict[str, Any]:
    provenance = verify_v2_inputs(queries_path, snapshot_root, provenance_path)
    _verify_hash(pool_path, provenance["pool_sha256"])
    query_rows = [json.loads(line) for line in queries_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    near_miss = {query["query_id"]: query["near_miss"] for query in query_rows}
    if len(near_miss) != len(query_rows) or any(type(flag) is not bool for flag in near_miss.values()):
        raise ValueError("Question IDs must be unique and near_miss must be boolean")
    questions = {query["query_id"]: query["question"] for query in query_rows}
    with pool_path.open(encoding="utf-8", newline="") as handle:
        pool = list(csv.DictReader(handle))
    pairs = {(row["query_id"], row["issue_number"]) for row in pool}
    if len(pairs) != len(pool) or {row["query_id"] for row in pool} != set(questions):
        raise ValueError("Pool pairs must be unique and cover all questions")
    for row in pool:
        if row["question"] != questions[row["query_id"]]:
            raise ValueError(f"Pool question differs from question file: {row['query_id']}")
    issue_rows = json.loads((snapshot_root / "issues.json").read_text(encoding="utf-8"))
    issues = {issue["number"]: issue for issue in issue_rows}
    if len(issues) != len(issue_rows):
        raise ValueError("Duplicate issue numbers in snapshot")
    comments: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for comment in json.loads((snapshot_root / "comments.json").read_text(encoding="utf-8")):
        if comment["issue_number"] not in issues:
            raise ValueError(f"Comment references missing issue {comment['issue_number']}")
        comments[comment["issue_number"]].append(comment)
    if any(int(row["issue_number"]) not in issues for row in pool):
        raise ValueError("Pool references an issue missing from the snapshot")
    review = provenance["review"]
    seed = review["seed"]
    parts = allocate_rows(pool, near_miss, seed=seed, calibration_count=review["calibration_pairs"],
                          shared_count=review["shared_agreement_pairs"])
    part_keys = [{(row["query_id"], row["issue_number"]) for row in part} for part in parts.values()]
    if set.union(*part_keys) != pairs or sum(map(len, part_keys)) != len(pairs):
        raise ValueError("Review partitions do not cover the pool exactly once")
    groups = {
        "calibration_a": parts["calibration"],
        "calibration_b": parts["calibration"],
        "review_a": parts["shared"] + parts["a_only"],
        "review_b": parts["shared"] + parts["b_only"],
    }
    prefix = "textual_1000_v2_"
    viewer_name = prefix + "review.html"
    outputs = [output_dir / viewer_name, output_dir / (prefix + "assignments.csv"),
               output_dir / (prefix + "review_allocation.json")]
    outputs.extend(output_dir / (prefix + name + ".csv") for name in groups)
    existing = [path for path in outputs if path.exists()]
    if existing:
        raise FileExistsError(f"Refusing to overwrite review artifacts: {existing}")
    output_dir.mkdir(parents=True, exist_ok=True)
    for offset, (name, rows) in enumerate(groups.items(), start=2):
        write_sheet(output_dir / (prefix + name + ".csv"), rows, seed=seed + offset, viewer_name=viewer_name)
    with (output_dir / (prefix + "assignments.csv")).open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["query_id", "issue_number", "assignment", "near_miss_unverified"])
        for group, rows in parts.items():
            writer.writerows((row["query_id"], row["issue_number"], group, near_miss[row["query_id"]])
                             for row in rows)
    render_viewer(output_dir / viewer_name, pool, issues, comments, rubric_path.read_text(encoding="utf-8"), seed=seed)

    def describe(rows: list[dict[str, str]]) -> dict[str, int | float]:
        total = len(rows)
        near = sum(near_miss[row["query_id"]] for row in rows)
        return {"rows": total, "near_miss_rows": near, "near_miss_percent": round(100 * near / total, 2) if total else 0.0}

    report = {
        "seed": seed,
        "viewer_shuffle_seed": seed + SEED_VIEWER_OFFSET,
        "sheet_shuffle_seeds": {name: seed + offset for offset, name in enumerate(groups, start=2)},
        "pool_pairs": len(pool),
        "partitions": {name: describe(rows) for name, rows in parts.items()},
        "sheets": {name: describe(rows) for name, rows in groups.items()},
        "partition_covers_pool_exactly_once": True,
        "calibration_excluded_from_agreement": True,
        "near_miss_status": "unverified",
    }
    (output_dir / (prefix + "review_allocation.json")).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare blind Textual v2 review sheets and frozen-snapshot viewer")
    parser.add_argument("--queries", type=Path, default=Path("evaluation/textual_1000_v2_queries.jsonl"))
    parser.add_argument("--pool", type=Path, default=Path("evaluation/textual_1000_v2_pool.csv"))
    parser.add_argument("--snapshot-root", type=Path, required=True)
    parser.add_argument("--rubric", type=Path, default=Path("evaluation/rubric.md"))
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation"))
    args = parser.parse_args()
    report = prepare(queries_path=args.queries, pool_path=args.pool, snapshot_root=args.snapshot_root,
                     rubric_path=args.rubric, output_dir=args.output_dir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
