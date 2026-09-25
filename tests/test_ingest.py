from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.ingest import collect_snapshot, normalize_text


@dataclass
class FakeGitHubClient:
    responses: dict[str, object]
    calls: list[str]

    def get_json(self, url: str):
        self.calls.append(url)
        return self.responses[url]


def test_normalize_text_preserves_meaningful_structure() -> None:
    raw = "  hello  \r\n\r\n    code = 1\r\n\r\n\r\nbye  "

    normalized = normalize_text(raw)

    assert normalized == "hello\n\n    code = 1\n\nbye"


def test_collect_snapshot_writes_filtered_issues_comments_and_manifest(tmp_path: Path) -> None:
    repository = "fastapi/fastapi"
    issues_url = "https://api.github.com/repos/fastapi/fastapi/issues?state=all&per_page=100&page=1"
    issue_one_comments_url = (
        "https://api.github.com/repos/fastapi/fastapi/issues/101/comments?per_page=100&page=1"
    )
    issue_two_comments_url = (
        "https://api.github.com/repos/fastapi/fastapi/issues/202/comments?per_page=100&page=1"
    )

    client = FakeGitHubClient(
        responses={
            issues_url: _load_json("tests/fixtures/github_issues_page.json"),
            issue_one_comments_url: [
                {
                    "id": 9001,
                    "body": "I saw the same behavior when the task closed over request-scoped state.",
                    "html_url": "https://github.com/fastapi/fastapi/issues/101#issuecomment-9001",
                    "created_at": "2026-01-05T12:00:00Z",
                    "author_association": "CONTRIBUTOR",
                }
            ],
            issue_two_comments_url: [
                {
                    "id": 9002,
                    "body": "A related workaround is to cast the value before validation.",
                    "html_url": "https://github.com/fastapi/fastapi/issues/202#issuecomment-9002",
                    "created_at": "2026-01-07T11:15:00Z",
                    "author_association": "MEMBER",
                }
            ],
        },
        calls=[],
    )

    snapshot = collect_snapshot(
        repository,
        client=client,
        max_issues=2,
        output_root=tmp_path,
        clock=lambda: datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
    )

    assert [issue.number for issue in snapshot.issues] == [101, 202]
    assert [comment.issue_number for comment in snapshot.comments] == [101, 202]
    assert len(snapshot.passages) == 4
    assert snapshot.manifest["issue_count"] == 2
    assert snapshot.manifest["comment_count"] == 2
    assert snapshot.output_dir.exists()

    issues_path = snapshot.output_dir / "issues.json"
    comments_path = snapshot.output_dir / "comments.json"
    passages_path = snapshot.output_dir / "passages.json"
    manifest_path = snapshot.output_dir / "snapshot_manifest.json"

    assert issues_path.exists()
    assert comments_path.exists()
    assert passages_path.exists()
    assert manifest_path.exists()

    issues_payload = json.loads(issues_path.read_text(encoding="utf-8"))
    comments_payload = json.loads(comments_path.read_text(encoding="utf-8"))
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert [item["number"] for item in issues_payload] == [101, 202]
    assert [item["issue_number"] for item in comments_payload] == [101, 202]
    assert manifest_payload["repository"] == repository
    assert manifest_payload["issue_count"] == 2
    assert manifest_payload["comment_count"] == 2

    assert issues_url in client.calls
    assert issue_one_comments_url in client.calls
    assert issue_two_comments_url in client.calls
    assert all("pull_request" not in issue for issue in issues_payload)


def _load_json(relative_path: str):
    return json.loads(Path(relative_path).read_text(encoding="utf-8"))
