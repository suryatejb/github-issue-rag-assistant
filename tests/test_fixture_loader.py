from pathlib import Path

from app.fixture_loader import build_passages, filter_issue_records, load_sample_fixture


def test_load_sample_fixture_parses_issues_comments_and_passages() -> None:
    fixture_path = Path("data/sample_fixture.json")

    issues, comments = load_sample_fixture(fixture_path)
    passages = build_passages(issues, comments)

    assert len(issues) == 2
    assert len(comments) == 2
    assert [issue.number for issue in issues] == [101, 202]
    assert [comment.issue_number for comment in comments] == [101, 202]
    assert len(passages) == 4
    assert passages[0].kind == "issue_body"
    assert passages[0].text == f"{issues[0].title}\n\n{issues[0].body}"
    assert passages[2].kind == "comment"
    assert passages[0].source_url == "https://github.com/fastapi/fastapi/issues/101"
    assert passages[2].source_url == "https://github.com/fastapi/fastapi/issues/101#issuecomment-9001"


def test_filter_issue_records_excludes_pull_request_records() -> None:
    raw_records = Path("tests/fixtures/github_issues_page.json").read_text(encoding="utf-8")

    import json

    records = json.loads(raw_records)
    filtered = filter_issue_records(records)

    assert [record["number"] for record in filtered] == [101, 202]
    assert all("pull_request" not in record for record in filtered)
