from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.schemas import HealthResponse, IssueCardResponse, SearchRequest, SearchResponse
from app.search import SearchIndex


app = FastAPI(title="GitHub Issue RAG Assistant")
search_index = SearchIndex.from_snapshot(Path("data/snapshots"))


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        indexed_passages=len(search_index.passages),
    enabled_modes=search_index.enabled_modes,
    )


@app.post("/api/search", response_model=SearchResponse)
def search(request: SearchRequest) -> SearchResponse:
    try:
        results = search_index.search(request.question, mode=request.mode, top_k=request.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return SearchResponse(results=[IssueCardResponse(**asdict(card)) for card in results])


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
      input, button { font-size: 1rem; padding: 0.75rem 1rem; }
      input { width: min(100%, 640px); }
      button { cursor: pointer; }
      .meta { color: #6b7280; font-size: 0.95rem; }
      .snippet { margin-top: 0.5rem; line-height: 1.5; }
      .results { margin-top: 1rem; }
    </style>
  </head>
  <body>
    <h1>GitHub Issue RAG Assistant</h1>
    <p class="meta">Phase 3 search MVP: BM25, semantic search, and hybrid rank fusion over the current snapshot or sample fixture.</p>
    <form id="search-form">
      <input id="question" name="question" placeholder="Describe a developer problem" />
      <select id="mode" name="mode">
        <option value="bm25">BM25</option>
        <option value="semantic">Semantic</option>
        <option value="hybrid">Hybrid</option>
      </select>
      <button type="submit">Search</button>
    </form>
    <div id="results" class="results"></div>
    <script>
      const form = document.getElementById('search-form');
      const results = document.getElementById('results');
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const question = document.getElementById('question').value.trim();
        const mode = document.getElementById('mode').value;
        if (!question) return;
        const response = await fetch('/api/search', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({question, mode, top_k: 5})
        });
        const data = await response.json();
        results.innerHTML = data.results.map((item) => `
          <div class="card">
            <div><strong>#${item.issue_number}</strong> <a href="${item.url}">${item.title}</a></div>
            <div class="meta">${item.state} · passage ${item.matched_passage_id}</div>
            <div class="snippet">${item.snippet}</div>
          </div>
        `).join('');
      });
    </script>
  </body>
</html>
"""
