from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from math import log2
from pathlib import Path
from typing import Any, Iterable

from app.search import IssueCard, SearchIndex


DEFAULT_MODES = ("bm25", "semantic", "hybrid")
V2_QUERY_NAME = "textual_1000_v2_queries.jsonl"
V2_PROVENANCE = Path(__file__).resolve().parents[1] / "evaluation" / "textual_1000_v2_provenance.json"


@dataclass(slots=True)
class EvalQuery:
    query_id: str
    question: str


@dataclass(slots=True)
class Judgment:
    query_id: str
    issue_number: int
    relevance: int
    supports_answer: bool
    judge: str
    notes: str


@dataclass(slots=True)
class PoolRow:
    query_id: str
    question: str
    mode: str
    rank: int
    issue_number: int
    title: str
    state: str
    url: str
    matched_passage_id: str
    source_url: str
    snippet: str


@dataclass(slots=True)
class CardCount:
    query_id: str
    mode: str
    card_count: int


@dataclass(slots=True)
class ModeMetrics:
    mode: str
    precision_at_5: float
    ndcg_at_5: float
    success_at_5: float
    query_count: int
    judged_items: int
    unjudged_items: int


@dataclass(slots=True)
class QueryMetrics:
    query_id: str
    mode: str
    issue_numbers: list[int]
    grades: list[int | None]
    precision_at_5: float
    ndcg_at_5: float
    success_at_5: float


def load_queries(path: Path) -> list[EvalQuery]:
    queries: list[EvalQuery] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        queries.append(EvalQuery(query_id=payload["query_id"], question=payload["question"]))
    return queries


def load_judgments(path: Path) -> list[Judgment]:
    judgments: list[Judgment] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if not row.get("query_id"):
                continue
            judgments.append(
                Judgment(
                    query_id=row["query_id"],
                    issue_number=int(row["issue_number"]),
                    relevance=int(row["relevance"]),
                    supports_answer=_parse_bool(row.get("supports_answer", "false")),
                    judge=row.get("judge", ""),
                    notes=row.get("notes", ""),
                )
            )
    return judgments


def build_judgment_map(judgments: Iterable[Judgment]) -> dict[str, dict[int, Judgment]]:
    mapped: dict[str, dict[int, Judgment]] = defaultdict(dict)
    for judgment in judgments:
        if judgment.relevance not in {0, 1, 2}:
            raise ValueError(f"Invalid relevance for {judgment.query_id}, issue {judgment.issue_number}: {judgment.relevance}")
        if judgment.issue_number in mapped[judgment.query_id]:
            raise ValueError(f"Duplicate judgment for {judgment.query_id}, issue {judgment.issue_number}")
        mapped[judgment.query_id][judgment.issue_number] = judgment
    return mapped


def _search_cards(
    search_index: SearchIndex, question: str, *, mode: str, top_k: int, passage_candidates: int | None
) -> list[IssueCard]:
    if passage_candidates is None:
        return search_index.search(question, mode=mode, top_k=top_k)
    return search_index.search(question, mode=mode, top_k=top_k, passage_candidates=passage_candidates)


def build_pool_rows(
    search_index: SearchIndex, queries: Iterable[EvalQuery], *, top_k: int = 5,
    modes: Iterable[str] | None = None, passage_candidates: int | None = None,
    counts: list[CardCount] | None = None,
) -> list[PoolRow]:
    available_modes = list(modes or search_index.enabled_modes)
    rows: list[PoolRow] = []
    seen: set[tuple[str, int]] = set()

    for query in queries:
        for mode in available_modes:
            cards = _search_cards(search_index, query.question, mode=mode, top_k=top_k, passage_candidates=passage_candidates)
            if counts is not None:
                counts.append(CardCount(query.query_id, mode, len(cards)))
            for rank, card in enumerate(cards, start=1):
                key = (query.query_id, card.issue_number)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(
                    PoolRow(
                        query_id=query.query_id,
                        question=query.question,
                        mode=mode,
                        rank=rank,
                        issue_number=card.issue_number,
                        title=card.title,
                        state=card.state,
                        url=card.url,
                        matched_passage_id=card.matched_passage_id,
                        source_url=card.source_url,
                        snippet=card.snippet,
                    )
                )

    return rows


def evaluate_mode(
    search_index: SearchIndex, queries: Iterable[EvalQuery], judgments_by_query: dict[str, dict[int, Judgment]],
    *, mode: str, top_k: int = 5, passage_candidates: int | None = None,
    per_query: list[QueryMetrics] | None = None,
) -> ModeMetrics:
    queries = list(queries)
    precision_values: list[float] = []
    ndcg_values: list[float] = []
    success_values: list[float] = []
    judged_items = 0
    unjudged_items = 0

    for query in queries:
        results = _search_cards(search_index, query.question, mode=mode, top_k=top_k, passage_candidates=passage_candidates)
        query_judgments = judgments_by_query.get(query.query_id, {})
        if not query_judgments:
            raise ValueError(f"No relevance judgments for query {query.query_id}")
        grades = [
            query_judgments[card.issue_number].relevance if card.issue_number in query_judgments else None
            for card in results
        ]
        gains = [grade if grade is not None else 0 for grade in grades]
        judged_count = sum(card.issue_number in query_judgments for card in results)
        judged_items += judged_count
        unjudged_items += len(results) - judged_count
        precision = precision_at_k(gains, top_k)
        ndcg = ndcg_at_k(gains, [item.relevance for item in query_judgments.values()], top_k)
        success = success_at_k(gains, top_k)
        precision_values.append(precision)
        ndcg_values.append(ndcg)
        success_values.append(success)
        if per_query is not None:
            per_query.append(
                QueryMetrics(
                    query_id=query.query_id,
                    mode=mode,
                    issue_numbers=[card.issue_number for card in results],
                    grades=grades,
                    precision_at_5=precision,
                    ndcg_at_5=ndcg,
                    success_at_5=success,
                )
            )

    return ModeMetrics(
        mode=mode,
        precision_at_5=_mean(precision_values),
        ndcg_at_5=_mean(ndcg_values),
        success_at_5=_mean(success_values),
        query_count=len(queries),
        judged_items=judged_items,
        unjudged_items=unjudged_items,
    )


def precision_at_k(gains: list[int], k: int = 5) -> float:
    if k <= 0:
        return 0.0
    return sum(1 for gain in gains[:k] if gain >= 1) / k


def ndcg_at_k(gains: list[int], judged_gains: list[int], k: int = 5) -> float:
    if k <= 0:
        return 0.0
    actual = gains[:k]
    ideal = sorted(judged_gains, reverse=True)[:k]
    ideal_dcg = _dcg(ideal)
    return _dcg(actual) / ideal_dcg if ideal_dcg else 0.0


def success_at_k(gains: list[int], k: int = 5) -> float:
    return 1.0 if any(gain == 2 for gain in gains[:k]) else 0.0


def write_pool_csv(path: Path, rows: Iterable[PoolRow]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "query_id",
            "question",
            "mode",
            "rank",
            "issue_number",
            "title",
            "state",
            "url",
            "matched_passage_id",
            "source_url",
            "snippet",
        ])
        for row in rows:
            writer.writerow([
                row.query_id,
                row.question,
                row.mode,
                row.rank,
                row.issue_number,
                row.title,
                row.state,
                row.url,
                row.matched_passage_id,
                row.source_url,
                row.snippet,
            ])


def write_card_counts_csv(path: Path, counts: Iterable[CardCount]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["query_id", "mode", "card_count"])
        writer.writerows((row.query_id, row.mode, row.card_count) for row in counts)


def _verify_hash(path: Path, expected: str) -> None:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}: expected {expected}, got {actual}")


def verify_v2_inputs(queries_path: Path, snapshot_root: Path, provenance_path: Path = V2_PROVENANCE) -> dict[str, Any]:
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    _verify_hash(queries_path, provenance["query_sha256"])
    snapshot_manifest_path = snapshot_root / "snapshot_manifest.json"
    _verify_hash(snapshot_manifest_path, provenance["snapshot_manifest_sha256"])
    snapshot_manifest = json.loads(snapshot_manifest_path.read_text(encoding="utf-8"))
    for name in ("issues.json", "comments.json", "passages.json"):
        _verify_hash(snapshot_root / name, snapshot_manifest["sha256"][name])
    index_manifest_path = provenance_path.parent / provenance["index_manifest_file"]
    _verify_hash(index_manifest_path, provenance["index_manifest_sha256"])
    index_manifest = json.loads(index_manifest_path.read_text(encoding="utf-8"))
    if index_manifest["index_sha256"] != provenance["semantic_index_sha256"]:
        raise ValueError("Index manifest and provenance index hashes differ")
    _verify_hash(snapshot_root / index_manifest["index_file"], provenance["semantic_index_sha256"])
    return provenance


def write_metrics_csv(path: Path, metrics: Iterable[ModeMetrics], *, top_k: int = 5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "mode", f"precision_at_{top_k}", f"ndcg_at_{top_k}", f"success_at_{top_k}",
            "query_count", "judged_items", "unjudged_items",
        ])
        for metric in metrics:
            writer.writerow([
                metric.mode,
                f"{metric.precision_at_5:.4f}",
                f"{metric.ndcg_at_5:.4f}",
                f"{metric.success_at_5:.4f}",
                metric.query_count,
                metric.judged_items,
                metric.unjudged_items,
            ])


def write_per_query_csv(path: Path, rows: Iterable[QueryMetrics]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "query_id", "mode", "top5_issue_numbers", "top5_grades",
            "precision_at_5", "ndcg_at_5", "success_at_5",
        ])
        for row in rows:
            writer.writerow([
                row.query_id,
                row.mode,
                ";".join(str(issue) for issue in row.issue_numbers),
                ";".join("" if grade is None else str(grade) for grade in row.grades),
                f"{row.precision_at_5:.6f}",
                f"{row.ndcg_at_5:.6f}",
                f"{row.success_at_5:.6f}",
            ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval evaluation helpers for the GitHub issue assistant")
    parser.add_argument("--queries", type=Path, default=Path("evaluation/queries.jsonl"))
    parser.add_argument("--judgments", type=Path, default=Path("evaluation/judgments.csv"))
    parser.add_argument("--snapshot-root", type=Path, default=Path("data/snapshots"))
    parser.add_argument("--pool-output", type=Path, default=Path("evaluation/pool.csv"))
    parser.add_argument("--metrics-output", type=Path, default=Path("evaluation/metrics.csv"))
    parser.add_argument("--counts-output", type=Path)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--pool-top-k", type=int, default=5)
    parser.add_argument("--passage-candidates", type=int)
    parser.add_argument("--mode", choices=DEFAULT_MODES)
    parser.add_argument("--per-question-output", type=Path)
    parser.add_argument("--command", choices=["pool", "metrics"], default="metrics")
    args = parser.parse_args()

    if args.top_k < 1 or args.pool_top_k < 1 or (args.passage_candidates is not None and args.passage_candidates < 1):
        parser.error("--top-k, --pool-top-k and --passage-candidates must be at least 1")
    cutoff = args.pool_top_k if args.command == "pool" else args.top_k
    if args.passage_candidates is not None and args.passage_candidates < cutoff:
        parser.error("--passage-candidates must be at least the requested cutoff")
    provenance = None
    if args.queries.name == V2_QUERY_NAME:
        try:
            provenance = verify_v2_inputs(args.queries, args.snapshot_root, V2_PROVENANCE)
            search = provenance["search"]
            cutoff = args.pool_top_k if args.command == "pool" else args.top_k
            if cutoff != search["top_k"]:
                raise ValueError(f"v2 requires top_k={search['top_k']}")
            if args.passage_candidates is not None and args.passage_candidates != search["passage_candidates"]:
                raise ValueError(f"v2 requires passage_candidates={search['passage_candidates']}")
            args.passage_candidates = search["passage_candidates"]
        except (OSError, ValueError, KeyError) as exc:
            parser.error(f"Cannot verify v2 provenance: {exc}")
    search_index = SearchIndex.from_snapshot(args.snapshot_root)
    if provenance is not None and search_index.enabled_modes != provenance["search"]["modes"]:
        parser.error("Available retrieval modes do not match v2 provenance")
    modes = [args.mode] if args.mode else list(search_index.enabled_modes)
    unavailable_modes = [mode for mode in modes if mode not in search_index.enabled_modes]
    if unavailable_modes:
        parser.error(f"Unavailable retrieval modes: {', '.join(unavailable_modes)}")
    queries = load_queries(args.queries)
    if not queries:
        parser.error("The query file contains no questions.")

    if args.command == "pool":
        counts: list[CardCount] = []
        rows = build_pool_rows(
            search_index, queries, top_k=args.pool_top_k, passage_candidates=args.passage_candidates, counts=counts
        )
        write_pool_csv(args.pool_output, rows)
        if args.counts_output:
            write_card_counts_csv(args.counts_output, counts)
        short = sum(count.card_count < args.pool_top_k for count in counts)
        print(f"Lists with fewer than {args.pool_top_k} issue cards: {short}/{len(counts)}")
        print(f"Wrote {len(rows)} pooled rows to {args.pool_output}")
        return

    try:
        judgments = load_judgments(args.judgments)
        judgments_by_query = build_judgment_map(judgments)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"Cannot load judgments: {exc}")
    missing_queries = [query.query_id for query in queries if not judgments_by_query.get(query.query_id)]
    if missing_queries:
        parser.error(f"No relevance judgments for queries: {', '.join(missing_queries)}")
    per_query: list[QueryMetrics] = []
    metrics = [
        evaluate_mode(
            search_index, queries, judgments_by_query, mode=mode, top_k=args.top_k,
            passage_candidates=args.passage_candidates,
            per_query=per_query if args.per_question_output else None,
        )
        for mode in modes
    ]
    write_metrics_csv(args.metrics_output, metrics, top_k=args.top_k)

    for metric in metrics:
        print(
            f"{metric.mode}: Precision@{args.top_k}={metric.precision_at_5:.4f} "
            f"nDCG@{args.top_k}={metric.ndcg_at_5:.4f} Success@{args.top_k}={metric.success_at_5:.4f} "
            f"judged_items={metric.judged_items} unjudged_items={metric.unjudged_items}"
        )
    print(f"Wrote metrics to {args.metrics_output}")
    if args.per_question_output:
        write_per_query_csv(args.per_question_output, per_query)
        print(f"Wrote per-question results to {args.per_question_output}")


def _dcg(gains: list[int]) -> float:
    return sum((2**gain - 1) / log2(index + 2) for index, gain in enumerate(gains))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _parse_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


if __name__ == "__main__":
    main()
