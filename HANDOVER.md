# Project handover

## Current state

- The GitHub issue RAG application and its retrieval/generation paths are implemented.
- The frozen Textual v2 evaluation has 40 questions (30 intended answerable, 10 near-miss) and 354 pooled query–issue pairs.
- Retrieval metrics were computed for BM25, semantic, and hybrid retrieval under two judgment sets. The answerable metrics, near-miss Precision@5, per-question grades, paired bootstrap comparisons, and provenance are under `evaluation/results_v2/`.
- The paired answer experiment generated 80 answers using Qwen3 8B: 40 without retrieval and 40 with hybrid retrieval using five evidence chunks.
- All relevance and answer-quality labels in this evaluation were produced by AI models; no human review has been completed. The first relevance and answer-review labels were produced by Claude. The independent second-judge labels were produced by GPT-6.1 Terra. Local aliases in some files map `Surya` to Claude and `Benny` to GPT-6.1 Terra.
- The frozen raw snapshot, chunked snapshot, and semantic index are local and gitignored. Their paths, manifest information, and archive availability are documented in `evaluation/FROZEN_DATA.md`.

## Pending work

1. Optional human checks of the relevance and answer labels, including the blank calibration, review, and spot-check sheets.
2. Optional paired answer run with a second baseline prompt, if a prompt-sensitivity comparison is desired.
3. Final report that distinguishes AI-generated labels from any future human-verified analysis and documents the evaluation limits.

Do not describe the current labels as human-verified. Near-miss answerability is based on the frozen corpus and remains a claim to validate, not a guarantee about Textual documentation or other sources.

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

The answer run invokes a local model and should not be run merely to inspect existing results. The relevance second-judge display/check script `scripts/second_judge_tool.py` is absent from this checkout; the answer second-judge tool is `scripts/second_judge_answers_tool.py`. See `evaluation/README.md` for the asset inventory and the full reproduction workflow.
