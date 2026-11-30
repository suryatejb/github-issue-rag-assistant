from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Comment, Issue, Passage


def load_sample_fixture(path: Path) -> tuple[list[Issue], list[Comment]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    issues = [Issue.model_validate(item) for item in payload["issues"]]
    comments = [Comment.model_validate(item) for item in payload["comments"]]
    return issues, comments


def filter_issue_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [record for record in records if "pull_request" not in record]


def build_passages(issues: list[Issue], comments: list[Comment]) -> list[Passage]:
    passages: list[Passage] = []

    for issue in issues:
        passages.append(
            Passage(
                passage_id=f"issue-{issue.number}-body",
                issue_number=issue.number,
                kind="issue_body",
                source_url=issue.html_url,
                text="\n\n".join(part.strip() for part in (issue.title, issue.body) if part.strip()),
                position=0,
            )
        )

    for index, comment in enumerate(comments, start=1):
        passages.append(
            Passage(
                passage_id=f"comment-{comment.id}",
                issue_number=comment.issue_number,
                kind="comment",
                source_url=comment.html_url,
                text=comment.body.strip(),
                position=index,
            )
        )

    return passages
