# Project handover

## Current state

- The GitHub issue RAG application and its retrieval/generation paths are implemented.
- The frozen Textual v2 evaluation has 40 questions (30 intended answerable, 10 near-miss) and 354 pooled query–issue pairs.
- Retrieval metrics were computed for BM25, semantic, and hybrid retrieval under two judgment sets. The answerable metrics, near-miss Precision@5, per-question grades, paired bootstrap comparisons, and provenance are under `evaluation/results_v2/`.
- The paired answer experiment generated 80 answers using Qwen3 8B: 40 without retrieval and 40 with hybrid retrieval using five evidence chunks.
- The stored relevance and answer-quality labels were produced by AI models. The user reports that humans independently reviewed all 354 relevance pairs and all 80 answers and obtained the same results as Claude; individual human review records were not supplied for this update. The first relevance and answer-review labels were produced by Claude. The independent AI second-judge labels were produced by GPT-6.1 Terra. Local aliases in some files map `Surya` to Claude and `Benny` to GPT-6.1 Terra.
- The frozen raw snapshot, chunked snapshot, and semantic index are local and gitignored. Their paths, manifest information, and archive availability are documented in `evaluation/FROZEN_DATA.md`.

## Pending work

1. Retain the independent human review records and methodology if available, so the reported agreement can be audited.
2. Optionally run the paired answer experiment with a second baseline prompt for a prompt-sensitivity comparison.
3. Write the final report, distinguishing the stored AI labels from the user-reported human review and documenting the evaluation limits.

The human agreement is user-reported; no row-level human judgment records were supplied for this documentation update. Near-miss answerability is based on the frozen corpus and is not a guarantee about Textual documentation or other sources.

## Useful commands

From the repository root:

```powershell
# Run tests
pytest

# Start the local application
uvicorn app.main:app --reload

# Rebuild v2 retrieval metrics from the preserved snapshot and inputs
python -m scripts.evaluate --snapshot-root "data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255" `
  --queries evaluation\results_v2\answerable_queries.jsonl `
  --judgments evaluation\textual_1000_v2_ai_judgments.csv --command metrics `
  --top-k 5 --passage-candidates 15 `
  --metrics-output evaluation\results_v2\answerable_metrics.csv

# Start/resume the paired answer experiment (requires the configured local Ollama model)
python scripts/paired_answers_v2.py
```

The answer run invokes a local model and should not be run merely to inspect existing results. The relevance and answer second-judge tools are `scripts/second_judge_tool.py` and `scripts/second_judge_answers_tool.py`; both display capped evidence. See `evaluation/README.md` for the asset inventory and the full reproduction workflow.
