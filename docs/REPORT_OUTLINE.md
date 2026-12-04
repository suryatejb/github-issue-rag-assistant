# Report outline, with where each piece of evidence lives

[ ] = for you to fill in. Numbers are in RESULTS_SUMMARY.md.

1. Abstract (150 words): problem, system, evaluation, three findings, one limitation.
2. Introduction: why answering questions about a project's issues is hard; research question: does repository-specific issue retrieval improve answer correctness, evidence support, citation support and appropriate abstention versus the same model without retrieval? Contributions.
3. Background (half a page): BM25, dense retrieval, reciprocal-rank fusion, RAG, grounded citations.
4. System design: architecture diagram (GitHub API -> snapshot -> chunking -> BM25 and vector index -> search -> LangGraph answer workflow with citation validation -> FastAPI UI). Sources: README.md, HANDOVER.md, app/, scripts/. Explain design choices: pull requests excluded; issues and comments as separate passages; titles included in issue passages; token-aware chunking (<=255 tokens); two-retrieval-call limit; citation valid only if the ID is in the retrieved evidence.
5. Data: Textual snapshot, counts, date, selection rule (newest 1,000 issues), chunk statistics. Source: evaluation/FROZEN_DATA.md, snapshot manifests.
6. Evaluation design: questions (sampling with seed, source rules, near-miss construction and checks), pooling, rubric, AI judges, human check [fill in], metrics (Precision@5, nDCG@5 with pool-based ideal ranking, Success@5), answer experiment settings. Sources: evaluation/textual_1000_v2_question_report.md, rubric files.
7. Results: 7.1 retrieval (table and bootstrap), 7.2 answers (table), 7.3 near-miss behaviour, 7.4 judge agreement, 7.5 two or three worked examples (a win, a mode difference, a trap, a contradicted citation). Sources: evaluation/results_v2/, textual_1000_v2_answer_per_question.csv.
8. Discussion: why semantic beats BM25 here (users describe symptoms, issues use other words), why retrieval alone does not stop false premises, what a verification step would add.
9. Limitations and threats to validity: small question set, one repository, one embedding model, newest-issue sample, baseline prompt told to use evidence, capped text for the second judge, no multiple-comparison correction.
10. Reproducibility: hashes, commands, frozen data zips and location, test suite (67 tests), model versions. Sources: evaluation/README.md, provenance files.
11. Conclusion and future work: abstention step in the experiment, second baseline prompt, human labels at scale, more repositories, larger context.
Appendices: A rubrics, B the 40 questions, C team contributions [fill in who did what].
