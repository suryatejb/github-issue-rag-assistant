from __future__ import annotations

import argparse
from pathlib import Path

from app.experiment import OpenAICompatibleAnswerProvider, compare_answers, write_comparison_jsonl, write_review_csv
from app.search import SearchIndex
from scripts.evaluate import load_queries


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare answers from one model with and without GitHub issue retrieval"
    )
    parser.add_argument("--queries", type=Path, default=Path("evaluation/queries.jsonl"))
    parser.add_argument("--snapshot-root", type=Path, default=Path("data/snapshots"))
    parser.add_argument("--output", type=Path, default=Path("evaluation/answer_comparison.jsonl"))
    parser.add_argument("--review-output", type=Path, default=Path("evaluation/answer_comparison_review.csv"))
    parser.add_argument("--mode", choices=["bm25", "semantic", "hybrid"], default="bm25")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be at least 1")

    search_index = SearchIndex.from_snapshot(args.snapshot_root)
    if not search_index.stats or search_index.stats.get("source") != "snapshot":
        parser.error("No real snapshot found; collect a GitHub snapshot before running the experiment.")
    if args.mode not in search_index.enabled_modes:
        parser.error(f"Retrieval mode '{args.mode}' is unavailable for this snapshot.")

    try:
        provider = OpenAICompatibleAnswerProvider.from_environment()
    except ValueError as exc:
        parser.error(str(exc))

    queries = load_queries(args.queries)
    if not queries:
        parser.error("The query file contains no questions.")

    rows = compare_answers(
        search_index,
        provider,
        queries,
        mode=args.mode,
        top_k=args.top_k,
    )
    write_comparison_jsonl(args.output, rows)
    write_review_csv(args.review_output, rows)
    print(
        f"Wrote {len(rows)} paired comparisons ({len(rows) * 2} model requests) "
        f"using {provider.model} to {args.output} and {args.review_output}"
    )


if __name__ == "__main__":
    main()