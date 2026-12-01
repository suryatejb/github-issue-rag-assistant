import csv
from pathlib import Path

from scripts.prepare_textual_v2_review import allocate_rows, render_viewer, write_sheet


def test_review_allocation_is_disjoint_stratified_and_reproducible() -> None:
    rows = [
        {"query_id": f"q{index:02}", "issue_number": str(index)}
        for index in range(100)
    ]
    near_miss = {row["query_id"]: int(row["issue_number"]) >= 75 for row in rows}
    parts = allocate_rows(rows, near_miss, seed=123, calibration_count=10, shared_count=36)
    assert parts == allocate_rows(rows, near_miss, seed=123, calibration_count=10, shared_count=36)
    assert [len(parts[name]) for name in ("calibration", "shared", "a_only", "b_only")] == [10, 36, 27, 27]
    assert sum(near_miss[row["query_id"]] for row in parts["shared"]) in (8, 9, 10)
    keys = [(row["query_id"], row["issue_number"]) for group in parts.values() for row in group]
    assert len(keys) == len(set(keys)) == len(rows)


def test_review_sheet_is_blank_and_omits_system_metadata(tmp_path: Path) -> None:
    rows = [{
        "query_id": "q1", "question": "Question?", "issue_number": "1", "title": "Title",
        "mode": "semantic", "rank": "1", "snippet": "text",
    }]
    path = tmp_path / "sheet.csv"
    write_sheet(path, rows, seed=1, viewer_name="review.html")
    with path.open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["viewer_reference"] == "review.html#q1-1"
    assert all(not row[field] for field in ("relevance", "supports_answer", "judge", "notes"))
    assert "mode" not in row and "rank" not in row and "snippet" not in row


def test_viewer_escapes_and_displays_all_frozen_text(tmp_path: Path) -> None:
    rows = [{"query_id": "q1", "issue_number": "1", "question": "Question?", "mode": "semantic", "rank": "1"}]
    issues = {1: {
        "title": "Title", "state": "open", "created_at": "yesterday", "updated_at": "today",
        "closed_at": None, "repository": "owner/repo", "labels": ["bug"], "html_url": "url",
        "body": "<script>alert('issue')</script> END-OF-ISSUE",
    }}
    comments = {1: [
        {"id": 1, "created_at": "today", "author_association": "NONE", "html_url": "comment-1",
         "body": "FIRST-COMMENT"},
        {"id": 2, "created_at": "today", "author_association": "NONE", "html_url": "comment-2",
         "body": "SECOND-COMMENT"},
    ]}
    path = tmp_path / "viewer.html"
    render_viewer(path, rows, issues, comments, "THE RUBRIC", seed=1)
    text = path.read_text(encoding="utf-8")
    assert "THE RUBRIC" in text and "Question?" in text
    assert "&lt;script&gt;" in text and "<script>alert" not in text
    assert all(value in text for value in ("END-OF-ISSUE", "FIRST-COMMENT", "SECOND-COMMENT"))
    assert "semantic" not in text and 'rank="1"' not in text
