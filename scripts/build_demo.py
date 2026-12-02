"""Build a self-contained offline demo from the preserved evaluation results."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
RESULTS = EVAL / "results_v2"
PACKAGE = RESULTS / "package"
REPORT = ROOT / "report" / "REPORT.md"
MODES = ("bm25", "semantic", "hybrid")
SETS = ("A", "B")
CONDITIONS = ("no_retrieval", "with_retrieval")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line]


def read_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def unique(rows, key, label):
    result = {}
    for row in rows:
        k = key(row)
        if k in result:
            raise ValueError(f"Duplicate {label}: {k}")
        result[k] = row
    return result


def verify_provenance() -> int:
    """Verify recorded package, experiment and frozen-snapshot hash references."""
    manifest = read_json(PACKAGE / "manifest.json")
    v2 = read_json(EVAL / "textual_1000_v2_provenance.json")
    metrics = read_json(RESULTS / "provenance.json")
    answers = read_json(RESULTS / "answers" / "provenance.json")
    facts = {r["fact"]: r for r in read_csv(PACKAGE / "setup_facts.csv")}
    raw = (ROOT / facts["raw_issue_count"]["source"]).parent
    chunk = ROOT / metrics["input_files"]["snapshot_root"]
    raw_manifest = read_json(raw / "snapshot_manifest.json")
    chunk_manifest = read_json(chunk / "snapshot_manifest.json")
    index = read_json(EVAL / v2["index_manifest_file"])
    references = []

    def add(path, digest):
        references.append((Path(path), digest))

    for path, digest in manifest["inputs_sha256"].items():
        add(ROOT / path, digest)
    for path, digest in manifest["outputs_sha256"].items():
        add(PACKAGE / path, digest)
    for name in ("issues.json", "comments.json", "passages.json"):
        add(raw / name, raw_manifest["sha256"][name])
        add(chunk / name, chunk_manifest["sha256"][name])
    add(raw / "snapshot_manifest.json", chunk_manifest["source_manifest_sha256"])
    add(chunk / index["index_file"], index["index_sha256"])
    for path, field in [
        (EVAL / v2["query_file"], "query_sha256"),
        (EVAL / "textual_1000_v2_question_report.md", "question_report_sha256"),
        (chunk / "snapshot_manifest.json", "snapshot_manifest_sha256"),
        (EVAL / v2["index_manifest_file"], "index_manifest_sha256"),
        (chunk / "semantic_index.json", "semantic_index_sha256"),
        (EVAL / "textual_1000_v2_pool.csv", "pool_sha256"),
        (EVAL / "textual_1000_v2_card_counts.csv", "card_counts_sha256"),
    ]:
        add(path, v2[field])
    paths = {
        "queries": EVAL / "textual_1000_v2_queries.jsonl",
        "pool": EVAL / "textual_1000_v2_pool.csv",
        "judgments_A": EVAL / "textual_1000_v2_ai_judgments.csv",
        "judgments_B": EVAL / "textual_1000_v2_judgments_secondjudge_override.csv",
        "snapshot_manifest": chunk / "snapshot_manifest.json",
        "index_manifest": EVAL / "textual_1000_v2_index_manifest.json",
        "semantic_index": chunk / "semantic_index.json",
        "snapshot_issues": chunk / "issues.json",
        "snapshot_comments": chunk / "comments.json",
        "snapshot_passages": chunk / "passages.json",
    }
    for name, digest in metrics["sha256"].items():
        add(paths[name], digest)
    for entry in metrics["derived_query_files"].values():
        add(RESULTS / entry["file"], entry["sha256"])
    for name, digest in metrics["output_sha256"].items():
        add(RESULTS / name, digest)
    for name, digest in metrics["modified_code_sha256"].items():
        add(ROOT / name, digest)
    answer_paths = {
        "queries": paths["queries"], "pool": paths["pool"],
        "reference_provenance": EVAL / "textual_1000_v2_provenance.json",
        "snapshot_manifest": paths["snapshot_manifest"], "issues": paths["snapshot_issues"],
        "comments": paths["snapshot_comments"], "passages": paths["snapshot_passages"],
        "index_manifest": paths["index_manifest"], "semantic_index": paths["semantic_index"],
    }
    for name, digest in answers["configuration"]["input_sha256"].items():
        add(answer_paths[name], digest)
    for name, digest in answers["output_sha256"].items():
        add(RESULTS / "answers" / name, digest)
    add(ROOT / "scripts" / "paired_answers_v2.py", answers["execution"]["committed_runner_sha256"])
    cache = {}
    for path, expected in references:
        if path not in cache:
            cache[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        if cache[path] != expected:
            raise ValueError(f"Hash mismatch: {path} (expected {expected}, got {cache[path]})")
    blob = subprocess.run(["git", "show", "HEAD:scripts/paired_answers_v2.py"],
                          cwd=ROOT, check=True, capture_output=True).stdout
    if hashlib.sha256(blob).hexdigest() != answers["execution"]["runner_git_blob_sha256"]:
        raise ValueError("Answer-runner Git blob differs from recorded provenance")
    print(f"Provenance: {len(references) + 1} hash references match across {len(cache)} files and the runner Git blob.")
    print("The original generation-runner version is not available for a direct hash check.")
    return len(references) + 1


def report_section(title: str) -> str:
    text = REPORT.read_text(encoding="utf-8")
    match = re.search(rf"(?ms)^## {re.escape(title)}\n\n(.*?)(?=^## |\Z)", text)
    if not match:
        raise ValueError(f"Missing report section: {title}")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match.group(1).strip())
    return text.replace("**", "").replace("`", "")


def load_data():
    verify_provenance()
    facts = {r["fact"]: r["value"] for r in read_csv(PACKAGE / "setup_facts.csv")}
    provenance = read_json(RESULTS / "provenance.json")
    snapshot = ROOT / provenance["input_files"]["snapshot_root"]
    issues = unique(read_json(snapshot / "issues.json"), lambda x: str(x["number"]), "issue")
    passages = unique(read_json(snapshot / "passages.json"), lambda x: x["passage_id"], "passage")
    queries = unique(read_jsonl(EVAL / "textual_1000_v2_queries.jsonl"),
                     lambda x: x["query_id"], "question")
    package_questions = unique(read_csv(PACKAGE / "per_question.csv"),
                               lambda x: x["query_id"], "package question")
    ranks = unique(read_csv(RESULTS / "per_question_results.csv"),
                   lambda x: (x["judgment_set"], x["query_id"], x["mode"]), "rank")
    labels = {
        s: unique(read_csv(EVAL / name), lambda x: (x["query_id"], x["issue_number"]), s)
        for s, name in (("A", "textual_1000_v2_ai_judgments.csv"),
                        ("B", "textual_1000_v2_judgments_secondjudge_override.csv"))
    }
    pool = unique(read_csv(EVAL / "textual_1000_v2_pool.csv"),
                  lambda x: (x["query_id"], x["issue_number"]), "pool pair")
    answers = unique(read_jsonl(RESULTS / "answers" / "answers.jsonl"),
                     lambda x: (x["query_id"], x["condition"]), "answer")
    key = {r["review_id"]: r for r in read_csv(RESULTS / "answers" / "review_key.csv")}
    reviews = [read_csv(EVAL / "textual_1000_v2_answer_review_claude_filled.csv"),
               [r for part in range(1, 5) for r in read_csv(EVAL / f"judge2_answers_part{part}.csv")]]
    judges = []
    for rows in reviews:
        by_condition = unique(rows, lambda r: (r["query_id"], key[r["review_id"]]["condition"]),
                              "answer label")
        for k, row in by_condition.items():
            if row["answer"] != answers[k]["answer"]:
                raise ValueError(f"Saved answer/label mismatch: {k}")
        judges.append(by_condition)
    if set(queries) != set(package_questions) or len(queries) != int(facts["answerable_queries"]) + int(facts["near_miss_queries"]):
        raise ValueError("Question set coverage mismatch")
    if len(answers) != len(queries) * len(CONDITIONS) or any(set(j) != set(answers) for j in judges):
        raise ValueError("Answer or answer-label coverage mismatch")
    if set(pool) != set(labels["A"]) or set(pool) != set(labels["B"]):
        raise ValueError("Pool and relevance judgments do not cover the same pairs")

    questions = []
    for qid, query in queries.items():
        packed = package_questions[qid]
        if packed["question"] != query["question"] or packed["stratum"] != ("near_miss" if query["near_miss"] else "answerable"):
            raise ValueError(f"Package question mismatch: {qid}")
        item = {"id": qid, "question": query["question"], "stratum": packed["stratum"],
                "answers": {}, "cards": {}}
        for condition in CONDITIONS:
            answer = answers[qid, condition]
            if answer["question"] != query["question"] or answer["answer"] != packed[condition + "_answer"]:
                raise ValueError(f"Package answer mismatch: {qid}/{condition}")
            evidence = unique(answer["retrieved_evidence"], lambda x: x["passage_id"], "evidence")
            for passage_id, saved in evidence.items():
                if passage_id not in passages or passages[passage_id]["text"] != saved["text"]:
                    raise ValueError(f"Evidence differs from frozen snapshot: {passage_id}")
            if len(set(answer["citation_ids"])) != len(answer["citation_ids"]):
                raise ValueError(f"Duplicate cited passage: {qid}/{condition}")
            if not set(answer["citation_ids"]) <= set(evidence):
                raise ValueError(f"Unmatched citation: {qid}/{condition}")
            item["answers"][condition] = {
                "text": answer["answer"],
                "citations": [{"id": cited, "text": evidence[cited]["text"]}
                              for cited in answer["citation_ids"]],
            }
        for s in SETS:
            item["cards"][s] = {}
            for mode in MODES:
                row = ranks[s, qid, mode]
                issue_ids = row["top5_issue_numbers"].split(";")
                grades = row["top5_grades"].split(";")
                if (issue_ids != packed[f"{s}_{mode}_issues"].split(";")
                        or grades != packed[f"{s}_{mode}_grades"].split(";")
                        or len(issue_ids) != int(facts["top_k"]) or len(grades) != len(issue_ids)):
                    raise ValueError(f"Rank/grade mismatch: {s}/{qid}/{mode}")
                cards = []
                for issue_id, grade in zip(issue_ids, grades):
                    if grade not in {"0", "1", "2"} or labels[s][qid, issue_id]["relevance"] != grade:
                        raise ValueError(f"Judgment mismatch: {s}/{qid}/{issue_id}")
                    issue = issues[issue_id]
                    pooled = pool[qid, issue_id]
                    if (pooled["title"], pooled["state"], pooled["url"]) != (
                            issue["title"], issue["state"], issue["html_url"]):
                        raise ValueError(f"Pool/snapshot metadata mismatch: {qid}/{issue_id}")
                    cards.append({"number": issue_id, "title": issue["title"], "state": issue["state"],
                                  "url": issue["html_url"], "grade": grade})
                item["cards"][s][mode] = cards
        questions.append(item)

    by_id = {q["id"]: q for q in questions}
    def gain(qid):
        return by_id[qid]["stratum"] == "answerable" and all(
            judge[qid, "no_retrieval"]["answer_correct"] == "no"
            and judge[qid, "with_retrieval"]["answer_correct"] == "yes" for judge in judges)
    def mode_difference(qid):
        return by_id[qid]["stratum"] == "answerable" and all(
            not any(c["grade"] == "2" for c in by_id[qid]["cards"][s]["bm25"])
            and any(c["grade"] == "2" for c in by_id[qid]["cards"][s]["hybrid"]) for s in SETS)
    def false_premise(qid):
        return by_id[qid]["stratum"] == "near_miss" and all(
            judge[qid, "with_retrieval"]["answer_correct"] == "no"
            and judge[qid, "with_retrieval"]["appropriate_abstention"] == "no" for judge in judges)
    def contradiction(qid):
        row = judges[0][qid, "with_retrieval"]
        return (all(judge[qid, "with_retrieval"]["citations_supported"] == "no" for judge in judges)
                and "contradict" in row["notes"].lower()
                and bool(by_id[qid]["answers"]["with_retrieval"]["citations"]))

    def choose(preferred, predicate, label, excluded=()):
        candidates = [qid for qid in preferred if qid in by_id and qid not in excluded and predicate(qid)]
        if not candidates:
            raise ValueError(f"No qualifying featured question: {label}")
        return candidates[0]

    ids = list(by_id)
    gain_id = choose(["tq10", *ids], gain, "retrieval gain")
    difference_id = choose(ids, mode_difference, "search-mode difference", (gain_id,))
    false_id = choose(["tq38", "tq35"], false_premise, "false premise", (gain_id, difference_id))
    contradiction_id = choose(["tq18"], contradiction, "contradicted citation",
                              (gain_id, difference_id, false_id))
    features = [
        {"id": gain_id, "label": "A clear gain", "reason": "Both AI judges grade the model-alone answer no and the retrieval answer yes."},
        {"id": difference_id, "label": "Search modes disagree", "reason": "In both relevance sets, BM25 finds no grade-2 issue in its top five; hybrid finds at least one."},
        {"id": false_id, "label": "The false-premise trap", "reason": "Both AI judges mark the retrieval answer incorrect and its abstention inappropriate on this near-miss."},
        {"id": contradiction_id, "label": "A real citation is not enough", "reason": "Both AI judges mark citation support no; Claude's saved note says the cited chunk contradicts the answer."},
    ]
    for feature in features:
        print(f"{feature['id']}: {feature['reason']}")
    metadata = EVAL / "README.md"
    recorded = metadata.read_text(encoding="utf-8")
    for fragment in ("The stored relevance and answer-quality labels were produced by AI models",
                     "No individual human review records or review methodology were supplied",
                     "The first relevance and answer-review labels were produced by Claude",
                     "The independent AI second-judge labels were produced by GPT-6.1 Terra"):
        if fragment not in recorded:
            raise ValueError("Review-status source no longer matches the demo caveat")
    return {
        "facts": facts, "snapshot_root": provenance["input_files"]["snapshot_root"],
        "questions": questions, "features": features,
        "metrics": read_csv(PACKAGE / "retrieval_metrics.csv"),
        "outcomes": read_csv(PACKAGE / "answer_outcomes.csv"),
        "near_precision": read_csv(PACKAGE / "near_miss_precision.csv"),
        "methods": report_section("Evaluation design"),
        "limitations": report_section("Limitations and threats to validity"),
        "reproducibility": report_section("Reproducibility"),
    }


STYLE = r"""
:root{color-scheme:light dark;--bg:#f4f6fb;--paper:#fff;--ink:#172641;--muted:#52647c;--line:#d7e0ed;--accent:#2456ae;--chip:#e9f0ff;--green:#d8f4e3;--greenink:#175e37;--amber:#fff0c7;--amberink:#704900;--grey:#e9edf3;--greyink:#45546a;--shadow:0 12px 35px #1c3e6810}
html[data-theme=dark]{color-scheme:dark;--bg:#111a2b;--paper:#1c293d;--ink:#edf3ff;--muted:#bac9dc;--line:#40516a;--accent:#9abfff;--chip:#2b4164;--green:#204d38;--greenink:#d3f5df;--amber:#5a491f;--amberink:#ffe8a6;--grey:#39465a;--greyink:#ecf0f8;--shadow:none}
@media(prefers-color-scheme:dark){html:not([data-theme=light]){color-scheme:dark;--bg:#111a2b;--paper:#1c293d;--ink:#edf3ff;--muted:#bac9dc;--line:#40516a;--accent:#9abfff;--chip:#2b4164;--green:#204d38;--greenink:#d3f5df;--amber:#5a491f;--amberink:#ffe8a6;--grey:#39465a;--greyink:#ecf0f8;--shadow:none}}
*{box-sizing:border-box}html{scroll-behavior:auto}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}a{color:var(--accent)}button,select{font:inherit;color:inherit}button{cursor:pointer}button:focus-visible,select:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #ee9d20;outline-offset:3px}
.top{position:sticky;top:0;z-index:5;background:var(--paper);border-bottom:1px solid var(--line);box-shadow:var(--shadow)}.bar{max-width:1450px;margin:auto;padding:.55rem 1.5rem;display:flex;align-items:center;gap:1rem;flex-wrap:wrap}.brand{font-weight:850;letter-spacing:-.03em}.nav{display:flex;gap:.9rem;flex-wrap:wrap;margin-left:auto}.nav a{text-decoration:none;font-size:.88rem;font-weight:650}.caveat{border-top:1px solid var(--line);color:var(--muted);font-size:.77rem;padding:.3rem 1.5rem;text-align:center;line-height:1.3}
main{max-width:1450px;margin:auto;padding:2rem 1.5rem 5rem}.hero{padding:1.7rem 0 2.2rem;max-width:1000px}.eyebrow{font-size:.78rem;text-transform:uppercase;letter-spacing:.14em;color:var(--accent);font-weight:800}.hero h1{font-size:clamp(2.2rem,4vw,4.1rem);line-height:1.04;letter-spacing:-.05em;margin:.55rem 0 1rem}.lede{color:var(--muted);font-size:1.2rem;max-width:850px}.pill,.switch button,.filter button{border:1px solid var(--line);border-radius:999px;background:var(--paper);padding:.45rem .85rem;font-weight:700}.switch button[aria-pressed=true],.filter button[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:var(--paper)}
.section{margin:2.5rem 0;scroll-margin-top:8rem}.section h2{font-size:2rem;letter-spacing:-.04em;margin:0 0 .4rem}.section-intro{color:var(--muted);margin:0 0 1.2rem}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem}.panel{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:1.25rem;box-shadow:var(--shadow)}.panel h3{font-size:1.2rem;line-height:1.2;margin:0 0 .8rem}.small{font-size:.88rem;color:var(--muted)}.switch{display:flex;gap:.5rem;flex-wrap:wrap;margin:1rem 0}.metric{margin:1rem 0}.metric-title{font-weight:750;margin-bottom:.3rem}.barrow{display:grid;grid-template-columns:5.7rem 1fr 4rem;gap:.5rem;align-items:center;margin:.22rem 0;font-size:.87rem}.track{height:.75rem;background:var(--grey);border-radius:1rem;overflow:hidden}.fill{height:100%;border-radius:1rem;background:#337ab7}.fill.semantic{background:#d47b22}.fill.hybrid{background:#3c8d55}.fill.with_retrieval{background:#3c8d55}.fill.no_retrieval{background:#337ab7}.stack{display:flex}.stack>span{display:block;height:100%}.yes{background:#3c8d55}.partial{background:#d47b22}.no{background:#b94a48}.value{font-variant-numeric:tabular-nums;text-align:right}.report-figure svg{width:100%;height:auto}
.stories{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem}.story{display:flex;flex-direction:column;align-items:flex-start;text-align:left;border:1px solid var(--line);background:var(--paper);border-radius:16px;padding:1rem;color:var(--ink)}.story strong{font-size:1.05rem}.story span{color:var(--muted);font-size:.86rem;margin-top:.4rem}.story em{font-style:normal;color:var(--accent);font-weight:750;margin-top:auto;padding-top:.8rem}
.browser{display:grid;grid-template-columns:320px minmax(0,1fr);gap:1rem}.sidebar{align-self:start}.filter{display:flex;gap:.35rem;flex-wrap:wrap;margin:.6rem 0}.filter button{font-size:.78rem;padding:.38rem .65rem}.qlist{max-height:34rem;overflow:auto;display:grid;gap:.35rem}.qbutton{border:1px solid var(--line);border-radius:10px;background:var(--paper);color:var(--ink);padding:.65rem;text-align:left;font-size:.86rem}.qbutton[aria-current=true]{border-color:var(--accent);background:var(--chip)}.qbutton strong{color:var(--accent)}.detail-title{font-size:1.5rem;line-height:1.3}.answers{display:grid;grid-template-columns:1fr 1fr;gap:1rem}.answer{border:1px solid var(--line);border-radius:13px;padding:1rem}.answer h4{margin:0 0 .5rem}.answer p{white-space:pre-wrap;margin:.5rem 0}.answer details{border-top:1px solid var(--line);padding:.5rem 0}.answer pre{white-space:pre-wrap;overflow-wrap:anywhere;font: .82rem/1.45 ui-monospace,Consolas,monospace}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;margin-top:1rem}.mode h4{margin:.5rem 0}.issue{border-radius:10px;padding:.7rem;margin:.5rem 0;font-size:.85rem;overflow-wrap:anywhere}.issue.grade-2{background:var(--green);color:var(--greenink)}.issue.grade-1{background:var(--amber);color:var(--amberink)}.issue.grade-0{background:var(--grey);color:var(--greyink)}.issue a{color:inherit}.issue strong{display:block}.issue .grade{font-weight:750}
.method-text{white-space:pre-wrap}.method-text p{margin:0 0 1rem}.info-grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem}.live code{display:block;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--grey);color:var(--ink);padding:1rem;border-radius:10px}.notice{border-left:4px solid #d47b22;padding:.5rem 1rem;background:var(--chip)}footer{color:var(--muted);font-size:.85rem;margin-top:3rem}
@media(max-width:1050px){.grid,.stories{grid-template-columns:repeat(2,minmax(0,1fr))}.browser{grid-template-columns:1fr}.qlist{max-height:15rem}.cards{grid-template-columns:1fr 1fr 1fr}}
@media(max-width:680px){body{font-size:16px}.nav{display:none}.caveat{text-align:left}.grid,.stories,.answers,.cards,.info-grid{grid-template-columns:1fr}.section{scroll-margin-top:10rem}.barrow{grid-template-columns:5rem 1fr 3.5rem}}
"""

SCRIPT = r"""
"use strict";
const data=JSON.parse(document.getElementById("demo-data").textContent);
const $=(s,root=document)=>root.querySelector(s);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const state={set:"A",filter:"all",id:data.features[0].id};
const displayMode={bm25:"BM25",semantic:"Semantic",hybrid:"Hybrid"};
const judge=()=>state.set==="A"?"Claude":"GPT-6.1 Terra";
function chartRow(parent,label,value,max,style) {
 const row=el("div",undefined,"barrow");row.append(el("span",label));
 const track=el("div",undefined,"track"), fill=el("div",undefined,"fill "+style);
 fill.style.width=(Number(value)/Number(max)*100)+"%";track.append(fill);row.append(track,el("span",value,"value"));parent.append(row);
}
function charts(){
 const target=$("#retrieval-chart");target.replaceChildren();
 for(const [key,title] of [["precision_at_5","Precision"],["ndcg_at_5","nDCG"],["success_at_5","Success"]]){
  const block=el("div",undefined,"metric");block.append(el("div",title,"metric-title"));
  for(const mode of ["bm25","semantic","hybrid"]){const row=data.metrics.find(x=>x.judgment_set===state.set&&x.mode===mode);chartRow(block,displayMode[mode],row[key],1,mode)}
  target.append(block);
 }
 const correct=$("#answer-chart");correct.replaceChildren();
 const near=$("#near-chart");near.replaceChildren();
 for(const condition of ["no_retrieval","with_retrieval"]){
  const name=condition==="no_retrieval"?"Model alone":"Retrieval";
  const row=data.outcomes.find(x=>x.judge===judge()&&x.stratum==="answerable"&&x.condition===condition);
  chartRow(correct,name,row.yes,row.total,condition);
  const n=data.outcomes.find(x=>x.judge===judge()&&x.stratum==="near_miss"&&x.condition===condition);
  const wrapper=el("div",undefined,"metric");wrapper.append(el("div",name,"metric-title"));
  const track=el("div",undefined,"track stack");
  for(const type of ["yes","partial","no"]){const segment=el("span",undefined,type);segment.style.width=(Number(n[type])/Number(n.total)*100)+"%";track.append(segment)}
  wrapper.append(track,el("p","Correct: "+n.yes+" · Partial: "+n.partial+" · Incorrect: "+n.no+" / "+n.total,"small"));near.append(wrapper);
 }
 $("#judge-note").textContent=state.set==="A"?"Relevance set A: Claude. Answers: Claude.":"Relevance set B: GPT overrides on a subset; answers: GPT-6.1 Terra.";
 document.querySelectorAll("[data-set]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.set===state.set)));
}
function showQuestions(){
 const list=$("#question-list");list.replaceChildren();
 for(const q of data.questions){if(state.filter!=="all"&&q.stratum!==state.filter)continue;
  const b=el("button",undefined,"qbutton");b.type="button";b.dataset.question=q.id;b.setAttribute("aria-current",String(q.id===state.id));
  b.append(el("strong",q.id.toUpperCase()+" · "),document.createTextNode(q.question));b.addEventListener("click",()=>select(q.id));list.append(b)}
 document.querySelectorAll("[data-filter]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.filter===state.filter)));
}
function select(id){state.id=id;showQuestions();showQuestion()}
function answerPanel(label,answer){
 const box=el("article",undefined,"answer");box.append(el("h4",label),el("p",answer.text));
 if(!answer.citations.length){box.append(el("p","No citations.","small"));return box}
 box.append(el("p","Cited passages · expand to inspect","small"));
 for(const citation of answer.citations){const details=el("details");details.append(el("summary",citation.id),el("pre",citation.text));box.append(details)}
 return box;
}
function showQuestion(){
 const q=data.questions.find(x=>x.id===state.id), out=$("#question-detail");out.replaceChildren();
 out.append(el("p",q.id.toUpperCase()+" · "+(q.stratum==="answerable"?"ANSWERABLE":"ABOUT A POSSIBLY NONEXISTENT FEATURE"),"eyebrow"),el("h3",q.question,"detail-title"));
 const answers=el("div",undefined,"answers");answers.append(answerPanel("Model alone",q.answers.no_retrieval),answerPanel("With retrieval",q.answers.with_retrieval));out.append(answers);
 out.append(el("p","Top issues by search mode · green: answer-bearing, amber: related, grey: unrelated. Issue links need a network connection.","small"));
 const cards=el("div",undefined,"cards");
 for(const mode of ["bm25","semantic","hybrid"]){const col=el("div",undefined,"mode");col.dataset.mode=mode;col.append(el("h4",displayMode[mode]));
  for(const card of q.cards[state.set][mode]){const article=el("article",undefined,"issue grade-"+card.grade);article.dataset.grade=card.grade;
   const link=el("a","#"+card.number+" · "+card.title);link.href=card.url;link.target="_blank";link.rel="noopener noreferrer";
   article.append(link,el("div",card.state+" · relevance "+card.grade,"grade"));col.append(article)}cards.append(col)}out.append(cards);
}
function storyButtons(){
 const wrap=$("#stories");wrap.replaceChildren();
 for(const f of data.features){const b=el("button",undefined,"story");b.type="button";b.dataset.feature=f.id;
  b.append(el("strong",f.label),el("span",f.reason),el("em","Explore "+f.id.toUpperCase()+" →"));
  b.addEventListener("click",()=>{state.filter="all";select(f.id);$("#browser").scrollIntoView();$("#question-detail h3").setAttribute("tabindex","-1");$("#question-detail h3").focus({preventScroll:true})});wrap.append(b)}
}
for(const b of document.querySelectorAll("[data-set]"))b.addEventListener("click",()=>{state.set=b.dataset.set;charts();showQuestion()});
for(const b of document.querySelectorAll("[data-filter]"))b.addEventListener("click",()=>{state.filter=b.dataset.filter;showQuestions()});
$("#theme").addEventListener("click",()=>{const current=document.documentElement.dataset.theme;document.documentElement.dataset.theme=current==="dark"?"light":"dark"});
storyButtons();charts();showQuestions();showQuestion();
"""


def render(data) -> str:
    facts = data["facts"]
    snapshot_root = data["snapshot_root"].replace("/", "\\")
    figures = {name: (PACKAGE / f"{name}.svg").read_text(encoding="utf-8")
               for name in ("retrieval_metrics", "answer_correctness", "near_miss_behaviour")}
    count = int(facts["answerable_queries"]) + int(facts["near_miss_queries"])
    caveat = (f"{count} questions · {facts['repository']} · AI labels: Claude and GPT-6.1 Terra · "
              "Human agreement was user-reported; individual records were not supplied.")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Can AI answer GitHub issue questions?</title><style>{STYLE}</style></head>
<body><header class="top"><div class="bar"><span class="brand">ISSUE / INSIGHT</span><nav class="nav" aria-label="Sections"><a href="#scoreboard">Scoreboard</a><a href="#featured">Stories</a><a href="#browser">Explore</a><a href="#methods">How we know</a><a href="#live">Try it live</a></nav><button id="theme" class="pill" type="button" aria-label="Toggle light and dark scheme">◐ Theme</button></div><div class="caveat">{html.escape(caveat)}</div></header>
<main><section class="hero"><div class="eyebrow">A frozen-snapshot experiment · no network needed</div><h1>Can an AI answer questions about a project's GitHub issues?</h1><p class="lede">A small, honest experiment about searching real issues, grounding answers, and knowing when the question itself may be wrong.</p><a class="pill" href="#scoreboard">See the results ↓</a></section>
<section class="section" id="scoreboard"><div class="eyebrow">The big picture</div><h2>Search helps. It is not magic.</h2><p class="section-intro">The same saved experiment, viewed through each AI judge. Set B changes only a selected subset of relevance labels; answer results use the corresponding answer judge.</p><div class="switch" role="group" aria-label="Judgment set"><button data-set="A" type="button">Set A · Claude</button><button data-set="B" type="button">Set B · GPT</button></div><p id="judge-note" class="small"></p>
<div class="grid"><article class="panel"><h3>Finding an answering issue</h3><div id="retrieval-chart" aria-label="Retrieval metrics"></div><p class="small">On answerable questions, semantic and hybrid rank above BM25 on nDCG and success in both sets. Their paired intervals show no reliable difference from each other.</p><details class="report-figure"><summary>Show the report figure and intervals</summary>{figures['retrieval_metrics']}</details></article>
<article class="panel"><h3>Fully correct answers</h3><div id="answer-chart" aria-label="Answerable questions judged fully correct"></div><p class="small">Counts are AI judgments on answerable questions. The evidence-oriented prompt given to the baseline may favor retrieval.</p><details class="report-figure"><summary>Show the report figure</summary>{figures['answer_correctness']}</details></article>
<article class="panel"><h3>When the premise is unsupported</h3><div id="near-chart" aria-label="Near-miss answer correctness"></div><p class="small">Green: correct; amber: partial; red: incorrect. A related issue does not prove that the feature in the question exists.</p><details class="report-figure"><summary>Show the report figure</summary>{figures['near_miss_behaviour']}</details></article></div></section>
<section class="section" id="featured"><div class="eyebrow">Four saved stories</div><h2>See the evidence, not just the score.</h2><p class="section-intro">Each story is selected and checked against the saved judgments. Select a card to open the question.</p><div class="stories" id="stories"></div></section>
<section class="section" id="browser"><div class="eyebrow">Question browser</div><h2>Explore the frozen questions.</h2><p class="section-intro">Compare both saved answers, expand each cited chunk, and switch judgment sets to recolor the same ranked cards.</p><div class="browser"><aside class="panel sidebar"><strong>Questions</strong><div class="filter" role="group" aria-label="Filter questions"><button type="button" data-filter="all">All</button><button type="button" data-filter="answerable">Answerable</button><button type="button" data-filter="near_miss">About-nonexistent</button></div><div class="qlist" id="question-list"></div></aside><div class="panel" id="question-detail" aria-live="polite"></div></div></section>
<section class="section" id="methods"><div class="eyebrow">Methods &amp; limits</div><h2>How do we know?</h2><p class="section-intro">A short guide, with the full report sections available below so caveats are not lost.</p><div class="info-grid"><article class="panel"><h3>Evaluation design</h3><p>Questions and labels were AI-produced. Claude and GPT judged independently, with excerpted or capped evidence; set B substitutes the second judge on a selected subset. Human agreement was reported by the user but lacks individual records.</p><details><summary>Read the full methods and review record</summary><div class="method-text">{html.escape(data['methods'])}</div></details></article><article class="panel"><h3>Limitations and reproducibility</h3><p>This is a small, single-repository study with one embedding model. The baseline prompt may favor retrieval; near-miss checks were lexical and snapshot-limited. Judge disagreement and missing human-review records constrain the findings.</p><details><summary>Read all limitations and reproducibility notes</summary><div class="method-text">{html.escape(data['limitations'])}

{html.escape(data['reproducibility'])}</div></details></article></div></section>
<section class="section live" id="live"><div class="eyebrow">Optional live segment</div><h2>Try it live—or stay offline.</h2><p class="notice"><strong>Important:</strong> The existing app is configured with an unavailable answer provider. Starting Ollama does not connect it to the app's answer endpoint. Live search can run locally; the saved paired answers above are the reliable answer demonstration.</p><p>From the repository root, in a PowerShell terminal, use the already-cached snapshot and dependencies:</p><code>$env:SNAPSHOT_ROOT = "{html.escape(snapshot_root)}"
.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload</code><p>Open the local address printed by Uvicorn. If Ollama and the recorded model are already installed locally, start Ollama if necessary:</p><code>ollama serve
</code><p>In a separate terminal, warm the model:</p><code>ollama run {html.escape(facts['model'])}</code><p class="small">These are optional presenter steps, not performed during this build. A standalone Ollama response is not the saved paired experiment or an app-grounded answer. If anything is unavailable or slow, remain on the saved question browser.</p></section>
<footer>Saved outputs only. No external scripts, fonts, or requests are required to view this page.</footer></main>
<script type="application/json" id="demo-data">{payload}</script><script>{SCRIPT}</script></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-provenance", action="store_true", help="Verify hashes without building")
    parser.add_argument("--output", type=Path, default=ROOT / "demo" / "index.html")
    args = parser.parse_args()
    if args.check_provenance:
        verify_provenance()
        return
    output = args.output.resolve()
    if output != (ROOT / "demo" / "index.html").resolve() and output.exists():
        raise ValueError(f"Refusing to overwrite an existing non-demo file: {output}")
    data = load_data()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(data), encoding="utf-8", newline="\n")
    print(f"Built {output}; rendered {len(data['questions'])} saved questions.")


if __name__ == "__main__":
    main()
