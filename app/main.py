from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.generation import AnswerServiceUnavailableError, UnavailableAnswerProvider, ask_question
from app.schemas import AskRequest, AskResponse, CitationResponse, HealthResponse, IssueCardResponse, SearchRequest, SearchResponse, StatsResponse
from app.search import SearchIndex


app = FastAPI(title="GitHub Issue RAG Assistant")


def _configured_search_index() -> SearchIndex:
    configured_root = os.getenv("SNAPSHOT_ROOT")
    if configured_root is not None and not configured_root.strip():
        raise ValueError("SNAPSHOT_ROOT must not be empty.")
    root = Path(configured_root) if configured_root is not None else Path("data/snapshots")
    index = SearchIndex.from_snapshot(root)
    if configured_root is not None and (not index.stats or index.stats.get("source") != "snapshot"):
        raise ValueError(f"No snapshot found at SNAPSHOT_ROOT: {root}")
    return index


search_index = _configured_search_index()
answer_provider = UnavailableAnswerProvider()


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        indexed_passages=len(search_index.passages),
    enabled_modes=search_index.enabled_modes,
    )


@app.get("/api/stats", response_model=StatsResponse)
def stats() -> StatsResponse:
  stats_payload = search_index.stats or {
    "source": "sample_fixture",
    "repository": "fastapi/fastapi",
    "snapshot_timestamp_utc": None,
    "issue_count": 0,
    "comment_count": 0,
    "passage_count": len(search_index.passages),
    "enabled_modes": search_index.enabled_modes,
  }
  return StatsResponse(**stats_payload)


@app.post("/api/search", response_model=SearchResponse)
def search(request: SearchRequest) -> SearchResponse:
    try:
        results = search_index.search(request.question, mode=request.mode, top_k=request.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return SearchResponse(results=[IssueCardResponse(**asdict(card)) for card in results])


@app.post("/api/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    try:
        result = ask_question(
            search_index,
            question=request.question,
            mode=request.mode,
            top_k=request.top_k,
            provider=answer_provider,
        )
    except AnswerServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return AskResponse(
        answer=result.answer,
        answered=result.answered,
        citations=[CitationResponse(**asdict(citation)) for citation in result.citations],
        results=[IssueCardResponse(**asdict(card)) for card in result.results],
        attempts=result.attempts,
        trace=result.trace,
    )


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _index_html()


def _index_html() -> str:
    return """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>GitHub Issue RAG Assistant</title>
    <style>
      body { font-family: sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; background: #faf7f2; color: #1f2937; }
      .card { background: white; border: 1px solid #e5e7eb; border-radius: 12px; padding: 1rem; margin: 1rem 0; box-shadow: 0 8px 24px rgba(0,0,0,0.04); }
      .card.compact { padding: 0.75rem 1rem; margin-top: 0.5rem; }
      input, button { font-size: 1rem; padding: 0.75rem 1rem; }
      input { width: min(100%, 640px); }
      button { cursor: pointer; }
      .meta { color: #6b7280; font-size: 0.95rem; }
      .snippet { margin-top: 0.5rem; line-height: 1.5; }
      .results { margin-top: 1rem; }
      .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0.75rem; }
      .stat-value { font-size: 1.2rem; font-weight: 700; }
    </style>
  </head>
  <body>
    <h1>GitHub Issue RAG Assistant</h1>
    <p class="meta">Phase 3 search MVP: BM25, semantic search, and hybrid rank fusion over the current snapshot or sample fixture.</p>
    <div id="stats" class="card stats"></div>
    <form id="search-form">
      <input id="question" name="question" placeholder="Describe a developer problem" />
      <select id="mode" name="mode">
        <option value="bm25">BM25</option>
        <option value="semantic">Semantic</option>
        <option value="hybrid">Hybrid</option>
      </select>
      <button type="submit">Search</button>
      <button type="button" id="ask-button">Answer with sources</button>
    </form>
    <div id="answer" class="card" style="display:none"></div>
    <div id="results" class="results"></div>
    <script>
      const form = document.getElementById('search-form');
      const results = document.getElementById('results');
      const answer = document.getElementById('answer');
      const askButton = document.getElementById('ask-button');
      const stats = document.getElementById('stats');

      async function loadStats() {
        const response = await fetch('/api/stats');
        const data = await response.json();
        stats.innerHTML = `
          <div class="card compact"><div class="meta">Repository</div><div class="stat-value">${data.repository}</div></div>
          <div class="card compact"><div class="meta">Issues</div><div class="stat-value">${data.issue_count}</div></div>
          <div class="card compact"><div class="meta">Comments</div><div class="stat-value">${data.comment_count}</div></div>
          <div class="card compact"><div class="meta">Passages</div><div class="stat-value">${data.passage_count}</div></div>
          <div class="card compact"><div class="meta">Modes</div><div class="stat-value">${data.enabled_modes.join(', ')}</div></div>
          <div class="card compact"><div class="meta">Snapshot</div><div class="stat-value">${data.snapshot_timestamp_utc || 'sample fixture'}</div></div>
        `;
      }

      async function runSearch(endpoint) {
        const question = document.getElementById('question').value.trim();
        const mode = document.getElementById('mode').value;
        if (!question) return;
        const response = await fetch(endpoint, {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({question, mode, top_k: 5})
        });
        return { ok: response.ok, status: response.status, data: await response.json() };
      }

      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const response = await runSearch('/api/search');
        if (!response.ok) {
          answer.style.display = 'none';
          results.innerHTML = `<div class="card">Search failed: ${response.data.detail || 'unexpected error'}</div>`;
          return;
        }
        const data = response.data;
        answer.style.display = 'none';
        results.innerHTML = data.results.map((item) => `
          <div class="card">
            <div><strong>#${item.issue_number}</strong> <a href="${item.url}">${item.title}</a></div>
            <div class="meta">${item.state} · passage ${item.matched_passage_id}</div>
            <div class="snippet">${item.snippet}</div>
          </div>
        `).join('');
      });

      askButton.addEventListener('click', async () => {
        const response = await runSearch('/api/ask');
        if (!response) return;
        if (!response.ok) {
          answer.style.display = 'block';
          answer.innerHTML = `<h2>Answer unavailable</h2><p>${response.data.detail || 'Service unavailable.'}</p>`;
          results.innerHTML = '';
          return;
        }
        const data = response.data;
        answer.style.display = 'block';
        answer.innerHTML = `
          <h2>${data.answered ? 'Answer' : 'Abstained'}</h2>
          <p>${data.answer}</p>
          <p class="meta">Trace: ${data.trace.join(' → ')}</p>
          <p class="meta">Attempts: ${data.attempts}</p>
          <p class="meta">Citations: ${data.citations.map((citation) => `#${citation.issue_number} (${citation.passage_id})`).join(', ')}</p>
        `;
        results.innerHTML = data.results.map((item) => `
          <div class="card">
            <div><strong>#${item.issue_number}</strong> <a href="${item.url}">${item.title}</a></div>
            <div class="meta">${item.state} · passage ${item.matched_passage_id}</div>
            <div class="snippet">${item.snippet}</div>
          </div>
        `).join('');
      });

      loadStats();
    </script>
  </body>
</html>
"""
