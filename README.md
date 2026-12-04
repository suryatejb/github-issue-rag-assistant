# GitHub Issue RAG Assistant

A FastAPI application for searching GitHub issues and comments and generating evidence-grounded answers. It supports BM25, sentence-transformers semantic retrieval, and reciprocal-rank-fusion hybrid retrieval. Answer citations are checked against retrieved passage IDs, and the bounded LangGraph workflow can abstain when evidence is insufficient.

## Setup

Requires Python 3.11.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
pytest
```

Install the optional semantic dependencies to chunk snapshots or build a sentence-transformers index:

```powershell
python -m pip install -e .[dev,semantic]
```

## Run the application

```powershell
uvicorn app.main:app --reload
```

The app exposes `GET /api/health`, `GET /api/stats`, `POST /api/search`, and `POST /api/ask`. If no real snapshot is configured, it can use the small offline fixture for the search demo.

## Collect and prepare data

Collect a local GitHub issue snapshot (set `GITHUB_TOKEN` in PowerShell to reduce API rate-limit interruptions):

```powershell
python scripts/collect_issues.py --repository owner/repository --max-issues 100
```

To create a token-bounded chunked snapshot and build an index, select the input and output directories explicitly:

```powershell
$raw = "data\snapshots\owner_repo\TIMESTAMP"
$derived = "data\derived_snapshots\owner_repo\TIMESTAMP-minilm"
python scripts/chunk_snapshot.py --snapshot $raw --output $derived
python scripts/build_index.py --snapshot-root $derived --backend sentence-transformers
$env:SNAPSHOT_ROOT = $derived
```

Snapshots, derived snapshots, and local semantic indexes are not committed. For the frozen v2 evaluation data, hashes, exact locations, and regeneration commands, see [evaluation/README.md](evaluation/README.md) and [evaluation/FROZEN_DATA.md](evaluation/FROZEN_DATA.md).

## Evaluation

The current evaluation uses a frozen 40-question Textual v2 set, a 354-pair retrieval pool, two AI-produced relevance-judgment sets, and a paired 80-answer experiment. Metrics, per-question outputs, answer artifacts, provenance, review status, and the commands used to reproduce them are documented in [evaluation/README.md](evaluation/README.md).

The user reports that humans independently reviewed all 354 relevance pairs and all 80 answers and obtained the same results as Claude. Individual human review records were not supplied for this update; see [evaluation/README.md](evaluation/README.md) for the scope and limitations of that report.

## Tests

Run the full offline suite with:

```powershell
pytest
```
