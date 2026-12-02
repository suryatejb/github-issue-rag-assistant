# Offline demo

Open `index.html` directly in a browser. It contains the data, styles and scripts it needs; no server or network connection is required. GitHub issue links are included for later reference but will not open offline. Use the judgment toggle, question filters and story buttons with a mouse or keyboard; expand a citation to inspect the saved chunk.

To rebuild from the repository root with the frozen inputs present:

```powershell
.\.venv\Scripts\python.exe scripts\build_demo.py --check-provenance
.\.venv\Scripts\python.exe scripts\build_demo.py
```

The builder checks available provenance hashes, confirms every ranking and relevance grade against the saved per-question results and labels, verifies cited evidence against the frozen chunked snapshot, and prints its featured selections. It stops on a mismatch. The original generation-runner version is unavailable for direct hash verification; the preserved committed runner and its Git blob are checked instead. It does not retrieve, run a model, regrade or edit the inputs. Original mixed-line-ending judgment files must be retained for their recorded hashes; see `evaluation/README.md`.

Use `TALK_TRACK.md` and `CHECKLIST.md` to present. The optional local app supports search, but `app.main` currently sets `UnavailableAnswerProvider`; starting Ollama does not connect live answer generation to the app. A standalone Ollama reply is not the paired RAG experiment. Use the saved answers as the primary, fully offline demonstration.
