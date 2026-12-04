from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def load_comparison_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"Expected a JSON object at {path}:{line_number}.")
        rows.append(row)
    return rows


def render_comparison_html(rows: list[dict[str, Any]]) -> str:
    if not rows:
        raise ValueError("No answer comparisons were found to render.")

    first_row = rows[0]
    model = _escape(first_row.get("model", "Unknown model"))
    mode = _escape(first_row.get("retrieval_mode", "unknown"))
    top_k = _escape(first_row.get("top_k", "unknown"))
    cards: list[str] = []
    navigation: list[str] = []

    for index, row in enumerate(rows):
        anchor = f"query-{index}"
        query_id = _escape(row.get("query_id", f"q{index + 1}"))
        question = _escape(row.get("question", ""))
        no_retrieval = row.get("no_retrieval") or {}
        with_retrieval = row.get("with_retrieval") or {}
        evidence = row.get("retrieved_evidence") or []
        navigation.append(f'<a href="#{anchor}">{query_id}</a>')
        cards.append(
            f"""<article class="query-card" id="{anchor}">
  <div class="query-label">Question {index + 1:02d} <span>{query_id}</span></div>
  <h2>{question}</h2>
  <div class="answer-grid">
    {_answer_panel("No retrieval", no_retrieval, [], "baseline")}
    {_answer_panel("With retrieval", with_retrieval, evidence, "retrieval")}
  </div>
</article>"""
        )

    count = len(rows)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Paired Answer Review</title>
  <style>
    :root {{ color-scheme: light; --ink: #17252d; --muted: #60717a; --line: #d7e0e2; --paper: #f4f7f6; --panel: #ffffff; --teal: #087e83; --coral: #bd5a45; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--paper); color: var(--ink); font-family: "Segoe UI", Tahoma, sans-serif; }}
    header {{ padding: 1.6rem clamp(1rem, 4vw, 3rem); background: #e6efed; border-bottom: 1px solid var(--line); }}
    .eyebrow {{ color: var(--teal); font-size: .75rem; font-weight: 700; text-transform: uppercase; }}
    h1 {{ margin: .35rem 0; font-family: Georgia, "Times New Roman", serif; font-size: 2rem; font-weight: 500; }}
    .metadata {{ color: var(--muted); font-size: .9rem; }}
    .layout {{ display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 1.5rem; max-width: 1440px; margin: 0 auto; padding: 1.5rem clamp(1rem, 4vw, 3rem); }}
    aside {{ position: sticky; top: 1rem; align-self: start; max-height: calc(100vh - 2rem); overflow: auto; }}
    label {{ display: block; margin-bottom: .4rem; font-size: .85rem; font-weight: 650; }}
    input {{ width: 100%; padding: .65rem .7rem; border: 1px solid #aebfc2; border-radius: 4px; background: white; color: var(--ink); font: inherit; }}
    #match-count {{ color: var(--muted); font-size: .8rem; }}
    nav {{ display: grid; gap: .15rem; margin-top: .8rem; }}
    nav a {{ padding: .4rem .5rem; border-radius: 3px; color: var(--teal); text-decoration: none; font-size: .84rem; }}
    nav a:hover, nav a:focus {{ background: white; outline-color: var(--teal); }}
    main {{ min-width: 0; }}
    .query-card {{ margin-bottom: 1.25rem; padding: clamp(1rem, 2vw, 1.5rem); border: 1px solid var(--line); border-radius: 6px; background: var(--panel); }}
    .query-label {{ color: var(--muted); font-size: .78rem; font-weight: 700; text-transform: uppercase; }}
    .query-label span {{ margin-left: .5rem; color: var(--teal); }}
    h2 {{ margin: .55rem 0 1.1rem; font-size: 1.12rem; line-height: 1.45; font-weight: 650; }}
    .answer-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .9rem; }}
    .answer-panel {{ min-width: 0; padding: 1rem; border: 1px solid var(--line); border-top: 3px solid var(--coral); border-radius: 4px; }}
    .answer-panel.retrieval {{ border-top-color: var(--teal); }}
    h3 {{ margin: 0 0 .7rem; font-size: .9rem; }}
    .answer {{ margin: 0; line-height: 1.6; white-space: pre-wrap; overflow-wrap: anywhere; }}
    .citations {{ margin-top: .8rem; color: var(--muted); font-size: .8rem; overflow-wrap: anywhere; }}
    details {{ margin-top: .9rem; border-top: 1px solid var(--line); padding-top: .7rem; }}
    summary {{ color: var(--teal); cursor: pointer; font-size: .84rem; font-weight: 650; }}
    .passage {{ margin-top: .8rem; padding: .7rem; background: #f3f7f6; border-left: 2px solid var(--teal); }}
    .passage-meta {{ color: var(--muted); font-size: .76rem; }}
    .passage-text {{ margin: .45rem 0 0; line-height: 1.5; white-space: pre-wrap; overflow-wrap: anywhere; font-size: .86rem; }}
    .source {{ display: inline-block; margin-top: .4rem; color: var(--teal); font-size: .8rem; }}
    [hidden] {{ display: none !important; }}
    @media (max-width: 760px) {{ .layout {{ grid-template-columns: 1fr; }} aside {{ position: static; max-height: none; }} nav {{ display: flex; flex-wrap: wrap; }} .answer-grid {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <header>
    <div class="eyebrow">Retrieval study / paired conditions</div>
    <h1>Answer comparison</h1>
    <div class="metadata">Model: {model} &nbsp; / &nbsp; Retrieval: {mode} &nbsp; / &nbsp; Passages: {top_k} &nbsp; / &nbsp; Questions: {count}</div>
  </header>
  <div class="layout">
    <aside>
      <label for="question-filter">Filter questions</label>
      <input id="question-filter" type="search" placeholder="Search question text">
      <p id="match-count">Showing {count} of {count} questions</p>
      <nav aria-label="Questions">{"".join(navigation)}</nav>
    </aside>
    <main>{"".join(cards)}</main>
  </div>
  <script>
    const filter = document.getElementById('question-filter');
    const cards = Array.from(document.querySelectorAll('.query-card'));
    const links = Array.from(document.querySelectorAll('nav a'));
    const countLabel = document.getElementById('match-count');
    filter.addEventListener('input', () => {{
      const term = filter.value.trim().toLowerCase();
      let visible = 0;
      cards.forEach((card, index) => {{
        const matches = card.textContent.toLowerCase().includes(term);
        card.hidden = !matches;
        links[index].hidden = !matches;
        if (matches) visible += 1;
      }});
      countLabel.textContent = `Showing ${{visible}} of ${{cards.length}} questions`;
    }});
  </script>
</body>
</html>
"""


def write_comparison_html(input_path: Path, output_path: Path) -> None:
    rows = load_comparison_rows(input_path)
    report = render_comparison_html(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")


def _answer_panel(title: str, answer: dict[str, Any], evidence: list[dict[str, Any]], condition: str) -> str:
    answer_text = _escape(answer.get("answer", ""))
    citations = answer.get("citation_ids") or []
    citation_text = ", ".join(_escape(citation) for citation in citations) or "None"
    evidence_section = ""
    if condition == "retrieval":
        evidence_items = "".join(_evidence_item(item) for item in evidence)
        evidence_section = f"""<details>
  <summary>Retrieved evidence ({len(evidence)})</summary>
  {evidence_items or '<p class="passage-meta">No passages retrieved.</p>'}
</details>"""

    return f"""<section class="answer-panel {condition}">
  <h3>{title}</h3>
  <p class="answer">{answer_text}</p>
  <div class="citations">Citations: {citation_text}</div>
  {evidence_section}
</section>"""


def _evidence_item(evidence: dict[str, Any]) -> str:
    passage_id = _escape(evidence.get("passage_id", "unknown passage"))
    issue_number = _escape(evidence.get("issue_number", "unknown"))
    kind = _escape(evidence.get("kind", "passage"))
    text = _escape(evidence.get("text", ""))
    source_url = evidence.get("source_url", "")
    source_link = _source_link(source_url)
    return f"""<div class="passage">
  <div class="passage-meta">Issue #{issue_number} / {kind} / {passage_id}</div>
  <p class="passage-text">{text}</p>
  {source_link}
</div>"""


def _source_link(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        return ""
    href = _escape(value)
    return f'<a class="source" href="{href}" target="_blank" rel="noopener noreferrer">Open source on GitHub</a>'


def _escape(value: Any) -> str:
    return html.escape(str(value), quote=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render saved paired answers as a read-only HTML report")
    parser.add_argument("--input", type=Path, default=Path("evaluation/answer_comparison.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("evaluation/answer_comparison.html"))
    args = parser.parse_args()

    try:
        write_comparison_html(args.input, args.output)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Rendered comparison report to {args.output}")


if __name__ == "__main__":
    main()