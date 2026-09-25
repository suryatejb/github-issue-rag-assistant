from __future__ import annotations

import json
from dataclasses import asdict, dataclass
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
    page = 1

    while len(issues) < max_issues:
        url = build_issues_url(repository, state="all", per_page=per_page, page=page)
        page_records = client.get_json(url)
        filtered_records = filter_issue_records(page_records)

        if not page_records:
            break

        for record in filtered_records:
            issues.append(Issue.model_validate(_prepare_issue_record(repository, record)))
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
) -> SnapshotBundle:
    current_time = clock() if clock is not None else datetime.now(UTC)
    collected_at_utc = current_time.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")

    issues = collect_issues(repository, client=client, max_issues=max_issues)

    comments: list[Comment] = []
    for issue in issues:
        comments.extend(collect_comments_for_issue(repository, issue.number, client=client))

    passages = build_passages(issues, comments)

    output_dir = _snapshot_output_dir(output_root, repository, collected_at_utc)
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "repository": repository,
        "collected_at_utc": collected_at_utc,
        "issue_count": len(issues),
        "comment_count": len(comments),
        "filtering_rules": [
            "state=all",
            "exclude records with pull_request field",
            f"first {max_issues} issues after filtering",
        ],
        "selection_rule": (
            f"Take the first {max_issues} issue records from the repository issues endpoint after filtering pull_request records; "
            "collect comments for each retained issue."
        ),
        "code_version": "0.1.0",
    }

    _write_json(output_dir / "issues.json", [issue.model_dump(mode="json") for issue in issues])
    _write_json(output_dir / "comments.json", [comment.model_dump(mode="json") for comment in comments])
    _write_json(output_dir / "passages.json", [passage.model_dump(mode="json") for passage in passages])
    _write_json(output_dir / "snapshot_manifest.json", manifest)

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
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _prepare_issue_record(repository: str, record: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(record)
    prepared["repository"] = repository
    prepared["title"] = normalize_text(prepared.get("title"))
    prepared["body"] = normalize_text(prepared.get("body"))
    return prepared


def _prepare_comment_record(issue_number: int, record: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(record)
    prepared["issue_number"] = issue_number
    prepared["body"] = normalize_text(prepared.get("body"))
    return prepared


def build_default_client(token: str | None = None) -> GitHubRESTClient:
    return GitHubRESTClient(token=token)
