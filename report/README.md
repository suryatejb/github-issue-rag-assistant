# Report build

From the repository root, with the original frozen package inputs present:

```powershell
.\.venv\Scripts\python.exe report\build_report.py
.\.venv\Scripts\python.exe report\check_numbers.py
python report\export_report.py
```

The export uses Pillow and a locally installed Chrome or Edge. It also writes DOCX when `python-docx` is available. Export bytes can vary with browser, fonts and platform. No command makes model calls or reruns retrieval. The build verifies the existing package manifest, so the original mixed-line-ending judgment files described in the evaluation guide are required.

The checker extracts digit-form numbers and common cardinal and ordinal number words, checks each report block against its declared package or provenance sources, and compares the entire report with deterministic regeneration. Tables and quantitative facts are inserted from those files; worked examples are selected by predicates over saved AI labels. Token matches alone cannot establish semantic correctness, and the checker does not verify figures' internal text or the correctness of the original labels. The complete-report comparison detects edits to either numeric or nonnumeric report content. Evidence and methodology require human interpretation.
