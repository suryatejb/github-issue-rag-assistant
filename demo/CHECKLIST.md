# Presenter checklist

- Open `index.html` by double-click with networking disabled. Check the theme, keyboard focus, both judgment sets, the question filters and expanded citations.
- Walk through `TALK_TRACK.md` once. The page is self-contained; GitHub links require a network connection and should not be opened during the offline demo.
- Before the presentation, confirm the frozen snapshot, semantic dependencies, cached embedding model and recorded Ollama model are already available locally. Do not download anything during the offline presentation.
- Optional warm-up, only if using a live local model: start Ollama if it is not already running (`ollama serve`), then in a separate terminal run `ollama run qwen3-8b-answer-v2-ctx8192:latest` and send a short prompt. Exit the session after warm-up. These steps run a model and were **not** performed while building the demo.
- Optional local search: from the repository root set `$env:SNAPSHOT_ROOT = "data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255"` and run `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`; open the local address it prints.
- The app is wired to `UnavailableAnswerProvider`: starting Ollama alone will not make its answer endpoint work. A standalone Ollama response is not the saved grounded experiment.
- Record a backup before presenting: with permission, use the machine's screen-recording tool to capture the offline page while stepping through each featured story, switching sets and opening a cited chunk. Stop recording, replay it with audio, and keep a local copy. Do not rely on an online recording service.
- If a model, embedding dependency, app or recording is slow or unavailable, skip live tools and use the self-contained saved-answer page; if the browser itself fails, play the local backup recording.
