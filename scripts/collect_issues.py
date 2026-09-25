from __future__ import annotations

import argparse
import os
from pathlib import Path

from app.ingest import build_default_client, collect_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect a fixed GitHub issue snapshot")
    parser.add_argument("--repository", default="fastapi/fastapi", help="owner/repo to collect")
    parser.add_argument("--max-issues", type=int, default=100, help="maximum number of issues to collect")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data/snapshots"),
        help="directory where snapshot folders will be written",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    token = os.getenv("GITHUB_TOKEN")
    client = build_default_client(token=token)
    snapshot = collect_snapshot(
        args.repository,
        client=client,
        max_issues=args.max_issues,
        output_root=args.output_root,
    )

    print(f"Collected {len(snapshot.issues)} issues and {len(snapshot.comments)} comments")
    print(f"Snapshot written to {snapshot.output_dir}")


if __name__ == "__main__":
    main()
