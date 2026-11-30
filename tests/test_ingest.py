from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.github_client import build_issues_url
from app.ingest import collect_issues, collect_snapshot, normalize_text
from app.search import _latest_snapshot
from scripts.collect_issues import parse_args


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


def test_collect_issues_deduplicates_across_pages() -> None:
    records = _load_json("tests/fixtures/github_issues_page.json")
    later_issue = dict(records[1], number=404)
    client = FakeGitHubClient(
        {
            build_issues_url("fastapi/fastapi", per_page=2, page=1): records[:2],
            build_issues_url("fastapi/fastapi", per_page=2, page=2): [records[1], later_issue],
        },
        [],
    )
    issues = collect_issues("fastapi/fastapi", client=client, max_issues=3, per_page=2)
    assert [issue.number for issue in issues] == [101, 202, 404]


def test_collect_snapshot_writes_filtered_issues_comments_and_manifest(tmp_path: Path) -> None:
    repository = "fastapi/fastapi"
    issues_url = "https://api.github.com/repos/fastapi/fastapi/issues?state=all&sort=created&direction=desc&per_page=100&page=1"
    issue_one_comments_url = (
        "https://api.github.com/repos/fastapi/fastapi/issues/101/comments?per_page=100&page=1"
    )
    issue_two_comments_url = (
        "https://api.github.com/repos/fastapi/fastapi/issues/202/comments?per_page=100&page=1"
    )

    issue_records = _load_json("tests/fixtures/github_issues_page.json")
    issue_records[0]["labels"] = [{"name": "bug", "color": "ffffff"}]
    client = FakeGitHubClient(
        responses={
            issues_url: issue_records,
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
    assert issues_payload[0]["labels"] == ["bug"]
    assert [item["issue_number"] for item in comments_payload] == [101, 202]
    assert manifest_payload["repository"] == repository
    assert manifest_payload["issue_count"] == 2
    assert manifest_payload["comment_count"] == 2
    assert manifest_payload["api_parameters"]["sort"] == "created"
    assert manifest_payload["api_parameters"]["direction"] == "desc"
    assert manifest_payload["passage_count"] == 4
    for name in ("issues.json", "comments.json", "passages.json"):
        assert manifest_payload["sha256"][name] == hashlib.sha256((snapshot.output_dir / name).read_bytes()).hexdigest()

    assert issues_url in client.calls
    assert issue_one_comments_url in client.calls
    assert issue_two_comments_url in client.calls
    assert all("pull_request" not in issue for issue in issues_payload)


def test_collection_resumes_frozen_selection_after_comment_failure(tmp_path: Path) -> None:
    repository = "fastapi/fastapi"
    issue_url = "https://api.github.com/repos/fastapi/fastapi/issues?state=all&sort=created&direction=desc&per_page=100&page=1"
    first_url = "https://api.github.com/repos/fastapi/fastapi/issues/101/comments?per_page=100&page=1"
    second_url = "https://api.github.com/repos/fastapi/fastapi/issues/202/comments?per_page=100&page=1"

    class InterruptedClient(FakeGitHubClient):
        def get_json(self, url: str):
            if url == second_url:
                raise RuntimeError("interrupted")
            return super().get_json(url)

    client = InterruptedClient({issue_url: _load_json("tests/fixtures/github_issues_page.json"), first_url: []}, [])
    clock = lambda: datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    with pytest.raises(RuntimeError, match="interrupted"):
        collect_snapshot(repository, client=client, max_issues=2, output_root=tmp_path, clock=clock)

    checkpoint = tmp_path / ".checkpoints" / "fastapi_fastapi" / "20260101T120000Z"
    assert (checkpoint / "issues.json").exists()
    assert (checkpoint / "comments" / "101.json").exists()
    assert not (checkpoint / "comments" / "202.json").exists()
    assert _latest_snapshot(tmp_path) is None
    resumed_client = FakeGitHubClient({second_url: []}, [])
    with pytest.raises(ValueError, match="must match"):
        collect_snapshot(repository, client=resumed_client, max_issues=3, output_root=tmp_path, resume_from=checkpoint)
    snapshot = collect_snapshot(
        repository, client=resumed_client, max_issues=2, output_root=tmp_path, resume_from=checkpoint
    )
    assert [issue.number for issue in snapshot.issues] == [101, 202]
    assert resumed_client.calls == [second_url]
    assert snapshot.manifest["issue_count"] == 2
    with pytest.raises(FileExistsError, match="already exists"):
        collect_snapshot(repository, client=resumed_client, max_issues=2, output_root=tmp_path, resume_from=checkpoint)


def test_resume_cli_loads_original_collection_settings(tmp_path: Path, monkeypatch) -> None:
    checkpoint = tmp_path / ".checkpoints" / "fastapi_fastapi" / "20260101T120000Z"
    checkpoint.mkdir(parents=True)
    (checkpoint / "collection.json").write_text(
        '{"repository":"fastapi/fastapi","max_issues":1000,"collected_at_utc":"2026-01-01T12:00:00Z"}',
        encoding="utf-8",
    )
    monkeypatch.setattr("sys.argv", ["collect_issues.py", "--resume", str(checkpoint)])
    args = parse_args()
    assert args.repository == "fastapi/fastapi"
    assert args.max_issues == 1000
    assert args.output_root == tmp_path.resolve()


def _load_json(relative_path: str):
    return json.loads(Path(relative_path).read_text(encoding="utf-8"))
