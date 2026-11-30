from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from app.ingest import build_default_client, collect_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect a fixed GitHub issue snapshot")
    parser.add_argument("--repository", help="owner/repo to collect (default: fastapi/fastapi)")
    parser.add_argument("--max-issues", type=int, help="maximum number of issues to collect (default: 100)")
    parser.add_argument(
        "--output-root",
        type=Path,
        help="directory where snapshot folders will be written (default: data/snapshots)",
    )
    parser.add_argument("--resume", type=Path, help="resume from a previously printed checkpoint directory")
    args = parser.parse_args()
    if args.resume is not None:
        checkpoint = args.resume.resolve()
        if len(checkpoint.parents) < 3 or checkpoint.parents[1].name != ".checkpoints":
            parser.error("--resume must point to a collection checkpoint directory")
        try:
            metadata = json.loads((checkpoint / "collection.json").read_text(encoding="utf-8"))
            repository = metadata["repository"]
            max_issues = metadata["max_issues"]
        except (OSError, ValueError, KeyError) as exc:
            parser.error(f"Cannot read collection checkpoint: {exc}")
        checkpoint_root = checkpoint.parents[2]
        if args.repository is not None and args.repository != repository:
            parser.error("--repository does not match the checkpoint")
        if args.max_issues is not None and args.max_issues != max_issues:
            parser.error("--max-issues does not match the checkpoint")
        if args.output_root is not None and args.output_root.resolve() != checkpoint_root:
            parser.error("--output-root does not match the checkpoint")
        args.repository = repository
        args.max_issues = max_issues
        args.output_root = checkpoint_root
        args.resume = checkpoint
    else:
        args.repository = args.repository or "fastapi/fastapi"
        args.max_issues = args.max_issues if args.max_issues is not None else 100
        args.output_root = args.output_root or Path("data/snapshots")
    if args.max_issues < 1:
        parser.error("--max-issues must be at least 1")
    return args


def main() -> None:
    args = parse_args()
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        print("Warning: GITHUB_TOKEN is not set; GitHub API rate limits may interrupt collection.", file=sys.stderr)
    client = build_default_client(token=token)
    snapshot = collect_snapshot(
        args.repository,
        client=client,
        max_issues=args.max_issues,
        output_root=args.output_root,
        resume_from=args.resume,
    )

    print(f"Collected {len(snapshot.issues)} issues and {len(snapshot.comments)} comments")
    print(f"Snapshot written to {snapshot.output_dir}")


if __name__ == "__main__":
    main()
