# Offline demo

Open `index.html` directly in a browser. It contains the data, styles and scripts it needs; no server or network connection is required. GitHub issue links are included for later reference but will not open offline. Use the judgment toggle, question filters and story buttons with a mouse or keyboard; expand a citation to inspect the saved chunk.

To rebuild from the repository root with the frozen inputs present:

```powershell
.\.venv\Scripts\python.exe scripts\build_demo.py --check-provenance
.\.venv\Scripts\python.exe scripts\build_demo.py
```

The builder checks available provenance hashes, confirms every ranking and relevance grade against the saved per-question results and labels, verifies cited evidence against the frozen chunked snapshot, and prints its featured selections. It stops on a mismatch. The original generation-runner version is unavailable for direct hash verification; the preserved committed runner and its Git blob are checked instead. It does not retrieve, run a model, regrade or edit the inputs. Original mixed-line-ending judgment files must be retained for their recorded hashes; see `evaluation/README.md`.

Use `TALK_TRACK.md` and `CHECKLIST.md` to present. The optional local app supports search, but `app.main` currently sets `UnavailableAnswerProvider`; starting Ollama does not connect live answer generation to the app. A standalone Ollama reply is not the paired RAG experiment. Use the saved answers as the primary, fully offline demonstration.

## Live Qwen comparison

The separate live interface uses the same frozen Textual snapshot and a small set of existing judged questions. Start Ollama with `qwen3-8b-answer-v2-ctx8192:latest` available locally, then from the repository root run:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.live_demo:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001. Select a prepared question and BM25, semantic, or hybrid, then select **Ask Qwen**. The page makes separate local model calls with no evidence and with the chosen mode's retrieved passages. The first semantic or hybrid search may take longer while the embedding model loads; the semantic dependencies and model must already be available. The live comparison is separate from the LangGraph workflow and from the saved evaluation, and it does not save or grade new answers.

Relevance grades are the saved Claude AI judgments for the exact question and issue; unseen pairs are labeled unjudged. User-reported human agreement is not supported by individual review records. Citation-ID validity checks membership in the provided evidence, not whether the evidence supports an answer. Previously saved Qwen answers are displayed for reference, not as verified ground truth.
