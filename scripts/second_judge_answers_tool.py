"""Print one part of the answer-review rows with reference evidence, and check the result.
Usage:
  python second_judge_answers_tool.py show --part 1 --snapshot RAW_SNAPSHOT_DIR --chunked CHUNKED_SNAPSHOT_DIR --queries QUERIES.jsonl --review review.csv
  python second_judge_answers_tool.py check --review review.csv --files judge2_answers_part1.csv ... judge2_answers_part4.csv
Parts: rows 1-20, 21-40, 41-60, 61-80 of review.csv.
"""
import argparse, csv, json, collections, sys
BOT = ("We found the following", "Thank you for your issue", "I hope I solved your issue", "Don't forget to [star]")
YN = {"yes", "partial", "no"}; YNA = {"yes", "partial", "no", "na"}

def cap(t, n): t = " ".join((t or "").split()); return t if len(t) <= n else t[:n] + " [...]"

def show(a):
    s = a.snapshot.rstrip("/") + "/"; c = a.chunked.rstrip("/") + "/"
    issues = {i["number"]: i for i in json.load(open(s + "issues.json", encoding="utf-8"))}
    com = collections.defaultdict(list)
    for x in json.load(open(s + "comments.json", encoding="utf-8")): com[x["issue_number"]].append(x)
    chunks = {p["passage_id"]: p for p in json.load(open(c + "passages.json", encoding="utf-8"))}
    qs = {}
    for l in open(a.queries, encoding="utf-8"):
        if l.strip(): d = json.loads(l); qs[d["query_id"]] = d
    rows = list(csv.DictReader(open(a.review, encoding="utf-8")))
    for r in rows[(a.part - 1) * 20: a.part * 20]:
        q = qs[r["query_id"]]; nm = q["near_miss"]
        n = q["near_miss_anchor_issue"] if nm else q["source_issue"]; i = issues[n]
        print(f"\n=== ROW {r['review_id']}  [{'NEAR-MISS: premise may not exist' if nm else 'ANSWERABLE'}]")
        print("QUESTION:", r["question"])
        print("ANSWER:", cap(r["answer"], 1500))
        ids = json.loads(r["citation_ids"] or "[]")
        print("CITED:", ids if ids else "none")
        for cid in ids[:4]:
            print("  CHUNK", cid, "::", cap(chunks[cid]["text"], 700) if cid in chunks else "NOT FOUND")
        print(f"REFERENCE ISSUE #{n} [{i['state']}]: {i['title']}")
        print("  BODY:", cap(i["body"], 2200))
        used = 0
        for x in com[n]:
            if x["body"].startswith(BOT): continue
            t = cap(x["body"], 700)
            if used + len(t) > 1800: print("  COMMENT: [more comments omitted]"); break
            used += len(t); print("  COMMENT:", t)

def check(a):
    want = [r["review_id"] for r in csv.DictReader(open(a.review, encoding="utf-8"))]
    got = {}
    for f in a.files:
        for r in csv.DictReader(open(f, encoding="utf-8")):
            k = r["review_id"]
            if k in got: sys.exit(f"duplicate {k}")
            if r["answer_correct"] not in YN: sys.exit(f"bad answer_correct {k}")
            for col in ("answer_supported", "citations_supported", "appropriate_abstention"):
                if r[col] not in YNA: sys.exit(f"bad {col} {k}")
            if not r["judge"].startswith("AI:"): sys.exit(f"judge must start with AI: {k}")
            got[k] = r
    miss = set(want) - set(got); extra = set(got) - set(want)
    print(f"rows {len(got)} / {len(want)}; missing {len(miss)}; extra {len(extra)}"); sys.exit(0 if not miss and not extra else 1)

p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
x = s.add_parser("show"); x.add_argument("--part", type=int, choices=[1, 2, 3, 4], required=True)
for k in ("snapshot", "chunked", "queries", "review"): x.add_argument("--" + k, required=True)
y = s.add_parser("check"); y.add_argument("--review", required=True); y.add_argument("--files", nargs="+", required=True)
a = p.parse_args(); show(a) if a.cmd == "show" else check(a)
