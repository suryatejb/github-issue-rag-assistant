"""Print capped evidence for the second judge, one part at a time, and check the result.
Usage:
  python second_judge_tool.py show  --part 1 --snapshot DIR --queries FILE.jsonl --subset second_judge_subset.csv
  python second_judge_tool.py check --subset second_judge_subset.csv --files judge2_part1.csv judge2_part2.csv
"""
import argparse, csv, json, collections, sys
BOT = ("We found the following", "Thank you for your issue", "I hope I solved your issue", "Don't forget to [star]")
BODY_HEAD, BODY_TAIL, COMMENT_EACH, COMMENT_TOTAL = 2200, 800, 900, 2500

def cap_body(t):
    t = t or ""
    return t if len(t) <= BODY_HEAD + BODY_TAIL else t[:BODY_HEAD] + "\n[... middle of body omitted ...]\n" + t[-BODY_TAIL:]

def show(a):
    snap = a.snapshot.rstrip("/") + "/"
    issues = {i["number"]: i for i in json.load(open(snap + "issues.json", encoding="utf-8"))}
    com = collections.defaultdict(list)
    for c in json.load(open(snap + "comments.json", encoding="utf-8")):
        com[c["issue_number"]].append(c)
    qs = {}
    for l in open(a.queries, encoding="utf-8"):
        if l.strip():
            d = json.loads(l); qs[d["query_id"]] = d["question"]
    rows = [r for r in csv.DictReader(open(a.subset, encoding="utf-8")) if r["part"] == str(a.part)]
    for r in rows:
        q, n = r["query_id"], int(r["issue_number"]); i = issues[n]
        print(f"\n=== PAIR {q} / #{n}  [{i['state']}]")
        print("QUESTION:", qs[q])
        print("TITLE:", i["title"])
        print("BODY:", " ".join(cap_body(i["body"]).split()))
        used = 0
        for c in com[n]:
            if c["body"].startswith(BOT): continue
            t = " ".join(c["body"].split())[:COMMENT_EACH]
            if used + len(t) > COMMENT_TOTAL:
                print("COMMENT: [further comments omitted for length]"); break
            used += len(t); print("COMMENT:", t)

def check(a):
    want = {(r["query_id"], r["issue_number"]) for r in csv.DictReader(open(a.subset, encoding="utf-8"))}
    got = {}
    for f in a.files:
        for r in csv.DictReader(open(f, encoding="utf-8")):
            k = (r["query_id"], r["issue_number"])
            if k in got: sys.exit(f"duplicate row {k}")
            if r["relevance"] not in {"0", "1", "2"}: sys.exit(f"bad relevance {k}")
            if r["supports_answer"] not in {"true", "false"}: sys.exit(f"bad supports_answer {k}")
            if r["supports_answer"] == "true" and r["relevance"] != "2": sys.exit(f"supports without grade 2 {k}")
            if not r["judge"].startswith("AI:"): sys.exit(f"judge must start with AI: {k}")
            got[k] = r
    miss = want - set(got); extra = set(got) - want
    print(f"rows {len(got)} / {len(want)}; missing {len(miss)}; extra {len(extra)}")
    sys.exit(0 if not miss and not extra else 1)

p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
x = s.add_parser("show"); x.add_argument("--part", type=int, required=True); x.add_argument("--snapshot", required=True)
x.add_argument("--queries", required=True); x.add_argument("--subset", required=True)
y = s.add_parser("check"); y.add_argument("--subset", required=True); y.add_argument("--files", nargs="+", required=True)
a = p.parse_args(); show(a) if a.cmd == "show" else check(a)
