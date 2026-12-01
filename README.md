# GitHub Issue RAG Assistant

This repository starts with a small offline slice of the larger project: typed issue/comment/passage models, a synthetic fixture, and tests that prove we can parse the fixture and filter pull-request records before we add retrieval or LangGraph.

## Local setup on Windows PowerShell

1. Create and activate a virtual environment.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install the project in editable mode with the test extras.

```powershell
python -m pip install -e .[dev]
```

3. Run the offline tests.

```powershell
pytest
```

## What is in this first milestone

- `app/models.py` defines the typed data models.
- `app/fixture_loader.py` loads the tiny synthetic fixture and turns issues/comments into searchable passages.
- `data/sample_fixture.json` contains two issues and two comments.
- `tests/fixtures/github_issues_page.json` contains a small raw GitHub-style page with a pull-request record so the filter can be tested.

The next step will be a real ingestion script, but only after this offline base is stable.

## Phase 1: real ingestion

The collector now lives in `scripts/collect_issues.py`. It fetches issues and comments from GitHub, filters out pull requests, and writes a timestamped snapshot under `data/snapshots/`.

Run it like this:

```powershell
python scripts/collect_issues.py --repository fastapi/fastapi --max-issues 100
```

The collector requests all issue states, sorted by creation time descending, and excludes pull requests. Issue titles and bodies are indexed together; comments are separate passages. The completed snapshot contains `issues.json`, `comments.json`, `passages.json`, and `snapshot_manifest.json`. The manifest records counts, API parameters, collection timestamps, and SHA-256 hashes of the three data files.

Set `GITHUB_TOKEN` in the same PowerShell session to reduce the chance of hitting GitHub's unauthenticated API rate limit. Do not commit the token. The collector prints its checkpoint directory before downloading issues. Once the issue selection has completed, it is frozen in the checkpoint; comments are saved after each issue. If interrupted, resume with the printed path:

```powershell
python scripts/collect_issues.py --resume "data\snapshots\.checkpoints\owner_repo\TIMESTAMP"
```

Resuming before issue selection completes restarts selection; after selection, already checkpointed issues and comments are reused. Collection spans time rather than representing an atomic GitHub state. Incomplete checkpoints are excluded from automatic snapshot discovery. Verify the final issue count (the requested maximum is not a guaranteed count) and retain the completed snapshot separately for reproducibility; snapshots and checkpoints are gitignored.

### Create a separate chunked snapshot

Install the semantic extra, then choose a frozen snapshot and a new output directory:

```powershell
python -m pip install -e .[dev,semantic]
$raw = "data\snapshots\owner_repo\TIMESTAMP"
$derived = "data\derived_snapshots\owner_repo\TIMESTAMP-minilm"
python scripts\chunk_snapshot.py --snapshot $raw --output $derived
```

The script verifies the source hashes, pins the embedding model revision, and writes a separate manifest with source and derived hashes, model details, and split counts. It keeps short passage IDs unchanged and splits only longer passages into lossless, non-overlapping chunks named with `#c1`, `#c2`, and so on. Every passage has fewer than 256 model tokens including special tokens. Both raw and derived snapshots are gitignored; preserve copies for reproduction.

Use the derived path explicitly for downstream commands:

```powershell
python scripts\build_index.py --snapshot-root $derived --backend sentence-transformers
python scripts\evaluate.py --snapshot-root $derived --command pool
$env:SNAPSHOT_ROOT = $derived
uvicorn app.main:app --reload
```

The semantic index uses the model revision recorded in the derived manifest and rejects a different model. The browser app uses `SNAPSHOT_ROOT` when set; otherwise it retains its default snapshot behavior. The paired experiment also accepts `--snapshot-root $derived`.

## Phase 2: BM25 search MVP

The app now has a minimal search layer in `app/search.py`, BM25 scoring in `app/retrieval/bm25.py`, and a FastAPI app in `app/main.py` with:

- `GET /api/health`
- `POST /api/search` for BM25 results
- a small browser page at `/`

Run the app with:

```powershell
uvicorn app.main:app --reload
```

If you have not collected a real snapshot yet, the app falls back to the tiny sample fixture in `data/sample_fixture.json` so the search demo still works offline.

## Phase 3: semantic and hybrid search

The project now supports a semantic dense index and reciprocal-rank fusion hybrid search.

To use a sentence-transformers model, install the semantic extra first:

```powershell
python -m pip install -e .[dev,semantic]
```

Then build the semantic index for the latest snapshot:

```powershell
python scripts/build_index.py --backend sentence-transformers --model sentence-transformers/all-MiniLM-L6-v2
```

If you want a fully offline deterministic build for development, use the hashing backend instead:

```powershell
python scripts/build_index.py --backend hashing
```

The search page now has a mode selector for `bm25`, `semantic`, and `hybrid`. Semantic and hybrid modes require a built semantic index; if one is not present yet, the app still runs in BM25 mode.

## Phase 4: grounded answers

The app now exposes `POST /api/ask` for evidence-grounded answers. The default configuration keeps search working even when no answer provider is installed; in that case, `/api/ask` returns a clear service-unavailable response instead of inventing an answer.

The answer path does three things:

1. Retrieves passages with the selected search mode.
2. Passes only those passages to the answer provider.
3. Validates every returned citation against the stored passage metadata before marking the answer as grounded.

The browser page also includes an `Answer with sources` button that shows the answer, trace, attempts, and citations when a provider is configured.

## Phase 5: bounded LangGraph workflow

The answer path is now driven by a LangGraph state machine with these steps:

1. Retrieve passages.
2. Assess whether the evidence is sufficient.
3. Rewrite the query once if the evidence is weak.
4. Retrieve again.
5. Generate an answer, validate citations, or abstain.

The workflow hard-caps retrieval to two calls per question and records a short trace such as `retrieved → insufficient_evidence → rewritten → retrieved → sufficient_evidence → generated_answer → validated_citations`.

The easiest way to see the two branches is to run the tests:

```powershell
pytest tests/test_graph.py
```

Those tests cover a first-search success, a successful rewrite, and an abstention after the second search still fails to find evidence.

## Phase 7: delivery polish

The app now exposes `GET /api/stats` and shows a compact snapshot summary on the home page. This makes the demo easier to explain because the UI can show the repository, issue count, comment count, passage count, enabled modes, and whether the current data came from a real snapshot or the tiny sample fixture.

To package the app for a demo host, use the included Dockerfile:

```powershell
docker build -t github-issue-rag-assistant .
docker run --rm -p 8000:8000 github-issue-rag-assistant
```

For local development, the regular `uvicorn app.main:app --reload` command still works.

## Phase 6: evaluation set and metrics

The evaluation files live under `evaluation/`:

- `rubric.md` explains the relevance labels.
- `queries.jsonl` contains fresh developer questions for the frozen corpus.
- `judgments.csv` is the pooled judgment template.
- `answer_review.csv` is the template for manual answer support review.

Use the evaluation script to generate a pooled candidate list before judging:

```powershell
python scripts/evaluate.py --command pool --pool-output evaluation/pool.csv
```

After filling `evaluation/judgments.csv`, run the metric report:

```powershell
python scripts/evaluate.py --command metrics --metrics-output evaluation/metrics.csv
```

The script reports Precision@5, nDCG@5, and Success@5 for each enabled retrieval mode on the same frozen corpus. The default pool contains the top five issues per mode before deduplication. Complete the judgments for every query before calculating metrics. The metrics report counts unjudged retrieved results separately; see `evaluation/rubric.md` for the relevance thresholds, nDCG normalization, and no-answer-query handling.

### Textual 1,000-issue evaluation: v2

The supplied `evaluation/textual_1000_v2_queries.jsonl` is unchanged. Its 30 intended-answerable and 10 near-miss questions are AI drafts, not human-verified; see the accompanying `evaluation/textual_1000_v2_question_report.md` for the drafter's sampling and checks. The report mentions a sampling script that is not included in this repository. A near-miss label is a hypothesis, not proof that the frozen corpus lacks an answer.

`evaluation/textual_1000_v2_provenance.json` pins the query, snapshot manifest, index manifest, semantic index and pool hashes, along with the search parameters. Git attributes preserve the hash-locked files' bytes across checkouts. The index manifest is a review manifest derived from the index's embedded metadata; there was no separate original index manifest. The v2 evaluation CLI verifies the query, snapshot data and index hashes before pooling or computing metrics. Changing the v2 question file causes it to refuse the run; use a new version and new provenance instead.

Pooling uses BM25, semantic and hybrid, top five issue cards, 15 passage candidates per mode, and RRF constant 60. The same 15-candidate parameter is enforced for v2 metrics. All 120 original query/mode lists returned five distinct cards, so the 10% threshold for increasing the candidate depth was not reached. The per-list report is `evaluation/textual_1000_v2_card_counts.csv`; `evaluation/textual_1000_v2_pool.csv` contains 354 deduplicated query–issue pairs. Each pool row records only the first matching mode and passage, not every mode that found it.

For review, open `evaluation/textual_1000_v2_review.html` locally. It shows the rubric and the frozen full issue and all its captured comments for each pair, without retrieval mode, rank, scores or AI labels. First each reviewer independently completes their own `textual_1000_v2_calibration_a.csv` or `textual_1000_v2_calibration_b.csv`: these contain the same 10 pairs and are excluded from agreement. Then use `textual_1000_v2_review_a.csv` and `textual_1000_v2_review_b.csv`, each with 190 rows. They share 36 pairs, stratified proportionally by pooled-pair near-miss status; the other 308 pairs are randomly split evenly. Seed and counts are recorded in `textual_1000_v2_review_allocation.json`. Keep the unblinded pool, assignments and question metadata away from reviewers during independent judging.

Record agreement and disagreements on the 36 shared pairs **before** discussion, resolve them, and produce one final judgment per pooled pair, including resolved calibration pairs. Validate question answerability independently and report answerable and no-answer results separately. The earlier AI draft and its sheets are in `evaluation/superseded/` for history only and must not be mixed with v2.

To reproduce the pool against the same frozen snapshot and index:

```powershell
$derived = "data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255"
python -m scripts.evaluate --snapshot-root $derived --queries evaluation\textual_1000_v2_queries.jsonl --command pool --pool-output evaluation\textual_1000_v2_pool.csv --counts-output evaluation\textual_1000_v2_card_counts.csv
```

`python -m scripts.prepare_textual_v2_review --snapshot-root $derived` regenerates the viewer and sheets only when their output files do not already exist, to avoid overwriting human work. Changing questions, collection, passage text, index or retrieval settings requires a new pool and fresh judgments. Snapshot directories are gitignored; keep the separately archived snapshot and index available.

## Paired answer experiment

To test whether issue retrieval helps answer quality, compare the same model with and without retrieved passages. The runner uses one OpenAI-compatible chat-completions endpoint and the same prompt and model for both conditions. It writes the model responses and retrieved evidence to JSONL, plus a two-row-per-question CSV for human review.

First, collect a real snapshot. Choose a repository and questions about project-specific issue discussions; recent issues can reduce, but do not guarantee elimination of, pretraining contamination.

```powershell
python scripts/collect_issues.py --repository owner/repo --max-issues 100
```

The earlier Textual paired run used a 30-issue, 76-comment snapshot. Its matching candidate query set is `evaluation/textual_queries.jsonl`: 20 questions about the collected discussions and 5 questions intended to have no answer in that snapshot. Review and rejudge those questions before using them with a different snapshot.

For a local Ollama model, start the Ollama server and set the endpoint and model in the same PowerShell session:

```powershell
$env:OPENAI_API_KEY = "ollama"
$env:OPENAI_MODEL = "qwen3:8b"
$env:OPENAI_BASE_URL = "http://localhost:11434/v1/"
python scripts/compare_answers.py --queries evaluation/textual_queries.jsonl --mode bm25 --top-k 1
```

The command makes two local model requests per question. Start with one passage per retrieval prompt because the Qwen3 8B model in the local setup has a 4K context window; you can raise `--top-k` after increasing its configured context if needed. The command refuses to run against the sample fixture, and tests use a fake provider so they make no network calls. Review both rows for each question in `evaluation/answer_comparison_review.csv`, filling in correctness, evidence support, citation support, and abstention judgments. The CSV includes retrieved passage text for judging the retrieval condition; keep the raw JSONL and review CSV with the frozen snapshot and record the model name, snapshot date, and prompt version when reporting results. The experiment runner creates outputs only; it does not calculate answer-quality metrics or establish that a citation semantically supports a claim.

To make a standalone, read-only presentation report from the saved JSONL (no model calls are made):

```powershell
python scripts/render_comparison.py
```

Open `evaluation/answer_comparison.html` in a browser. The report shows the two answers side by side, expandable retrieved passages, citations, and a question filter.
