from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .fixture_loader import build_passages, filter_issue_records
from .github_client import (
    GitHubClientProtocol,
    GitHubRESTClient,
    build_issue_comments_url,
    build_issues_url,
)
from .models import Comment, Issue, Passage


class SnapshotClock(Protocol):
    def __call__(self) -> datetime:
        raise NotImplementedError


@dataclass(slots=True)
class SnapshotBundle:
    repository: str
    collected_at_utc: str
    issues: list[Issue]
    comments: list[Comment]
    passages: list[Passage]
    output_dir: Path
    manifest: dict[str, Any]


def normalize_text(text: str | None) -> str:
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]

    compacted: list[str] = []
    blank_run = 0
    for line in lines:
        if line.strip():
            blank_run = 0
            compacted.append(line)
        else:
            blank_run += 1
            if blank_run <= 1:
                compacted.append("")

    return "\n".join(compacted).strip()


def collect_issues(
    repository: str,
    *,
    client: GitHubClientProtocol,
    max_issues: int,
    per_page: int = 100,
) -> list[Issue]:
    issues: list[Issue] = []
    seen_numbers: set[int] = set()
    page = 1

    while len(issues) < max_issues:
        url = build_issues_url(repository, state="all", per_page=per_page, page=page)
        page_records = client.get_json(url)
        filtered_records = filter_issue_records(page_records)

        if not page_records:
            break

        for record in filtered_records:
            issue = Issue.model_validate(_prepare_issue_record(repository, record))
            if issue.number in seen_numbers:
                continue
            seen_numbers.add(issue.number)
            issues.append(issue)
            if len(issues) >= max_issues:
                break

        if len(page_records) < per_page:
            break

        page += 1

    return issues


def collect_comments_for_issue(
    repository: str,
    issue_number: int,
    *,
    client: GitHubClientProtocol,
    per_page: int = 100,
) -> list[Comment]:
    comments: list[Comment] = []
    page = 1

    while True:
        url = build_issue_comments_url(repository, issue_number, per_page=per_page, page=page)
        page_records = client.get_json(url)

        if not page_records:
            break

        comments.extend(
            Comment.model_validate(_prepare_comment_record(issue_number, record))
            for record in page_records
        )

        if len(page_records) < per_page:
            break

        page += 1

    return comments


def collect_snapshot(
    repository: str,
    *,
    client: GitHubClientProtocol,
    max_issues: int,
    output_root: Path,
    clock: SnapshotClock | None = None,
    resume_from: Path | None = None,
) -> SnapshotBundle:
    if max_issues < 1:
        raise ValueError("max_issues must be at least 1")
    if resume_from is None:
        current_time = clock() if clock is not None else datetime.now(UTC)
        collected_at_utc = current_time.astimezone(UTC).isoformat().replace("+00:00", "Z")
        checkpoint = _snapshot_output_dir(output_root / ".checkpoints", repository, collected_at_utc)
        output_dir = _snapshot_output_dir(output_root, repository, collected_at_utc)
        if output_dir.exists():
            raise FileExistsError(f"Snapshot already exists: {output_dir}")
        checkpoint.mkdir(parents=True, exist_ok=False)
        metadata = {
            "repository": repository,
            "max_issues": max_issues,
            "collected_at_utc": collected_at_utc,
        }
        _write_json(checkpoint / "collection.json", metadata)
    else:
        checkpoint = resume_from
        metadata = json.loads((checkpoint / "collection.json").read_text(encoding="utf-8"))
        if metadata["repository"] != repository or metadata["max_issues"] != max_issues:
            raise ValueError("Checkpoint repository and max_issues must match the requested collection")
        collected_at_utc = metadata["collected_at_utc"]
        output_dir = _snapshot_output_dir(output_root, repository, collected_at_utc)
        if output_dir.exists():
            raise FileExistsError(f"Snapshot already exists: {output_dir}")

    print(f"Collection checkpoint: {checkpoint}", flush=True)
    issues_path = checkpoint / "issues.json"
    if issues_path.exists():
        issues = [Issue.model_validate(item) for item in json.loads(issues_path.read_text(encoding="utf-8"))]
        print(f"Resuming {len(issues)} frozen issues.", flush=True)
    else:
        issues = collect_issues(repository, client=client, max_issues=max_issues)
        _write_json(issues_path, [issue.model_dump(mode="json") for issue in issues])
        print(f"Selected and checkpointed {len(issues)} issues.", flush=True)

    comment_dir = checkpoint / "comments"
    comment_dir.mkdir(exist_ok=True)
    comments: list[Comment] = []
    for index, issue in enumerate(issues, start=1):
        comment_path = comment_dir / f"{issue.number}.json"
        if comment_path.exists():
            issue_comments = [
                Comment.model_validate(item) for item in json.loads(comment_path.read_text(encoding="utf-8"))
            ]
            if any(comment.issue_number != issue.number for comment in issue_comments):
                raise ValueError(f"Checkpoint contains comments for the wrong issue: {comment_path}")
        else:
            issue_comments = collect_comments_for_issue(repository, issue.number, client=client)
            _write_json(comment_path, [comment.model_dump(mode="json") for comment in issue_comments])
        comments.extend(issue_comments)
        print(f"Comments checkpointed: {index}/{len(issues)} (issue #{issue.number})", flush=True)

    passages = build_passages(issues, comments)
    staging_dir = checkpoint / "snapshot"
    staging_dir.mkdir(exist_ok=True)
    payloads = {
        "issues.json": [issue.model_dump(mode="json") for issue in issues],
        "comments.json": [comment.model_dump(mode="json") for comment in comments],
        "passages.json": [passage.model_dump(mode="json") for passage in passages],
    }
    for name, payload in payloads.items():
        _write_json(staging_dir / name, payload)

    manifest = {
        "repository": repository,
        "collected_at_utc": collected_at_utc,
        "completed_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "issue_count": len(issues),
        "comment_count": len(comments),
        "passage_count": len(passages),
        "api_parameters": {
            "state": "all",
            "sort": "created",
            "direction": "desc",
            "per_page": 100,
            "max_issues": max_issues,
        },
        "filtering_rules": [
            "state=all",
            "exclude records with pull_request field",
            f"first {max_issues} issues after filtering",
        ],
        "selection_rule": (
            f"Take the first {max_issues} issues sorted by creation time descending after filtering pull requests; "
            "freeze the selection, then collect comments for each retained issue."
        ),
        "sha256": {name: hashlib.sha256((staging_dir / name).read_bytes()).hexdigest() for name in payloads},
        "code_version": "0.1.0",
    }
    _write_json(staging_dir / "snapshot_manifest.json", manifest)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir.rename(output_dir)

    return SnapshotBundle(
        repository=repository,
        collected_at_utc=collected_at_utc,
        issues=issues,
        comments=comments,
        passages=passages,
        output_dir=output_dir,
        manifest=manifest,
    )


def _snapshot_output_dir(output_root: Path, repository: str, collected_at_utc: str) -> Path:
    safe_repository = repository.replace("/", "_")
    safe_timestamp = collected_at_utc.replace(":", "").replace("-", "")
    return output_root / safe_repository / safe_timestamp


def _write_json(path: Path, payload: Any) -> None:
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(path)


def _prepare_issue_record(repository: str, record: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(record)
    prepared["repository"] = repository
    prepared["title"] = normalize_text(prepared.get("title"))
    prepared["body"] = normalize_text(prepared.get("body"))
    prepared["labels"] = [
        label["name"] if isinstance(label, dict) else label
        for label in prepared.get("labels", [])
    ]
    return prepared


def _prepare_comment_record(issue_number: int, record: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(record)
    prepared["issue_number"] = issue_number
    prepared["body"] = normalize_text(prepared.get("body"))
    return prepared


def build_default_client(token: str | None = None) -> GitHubRESTClient:
    return GitHubRESTClient(token=token)
