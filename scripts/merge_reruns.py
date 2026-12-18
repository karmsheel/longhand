"""Merge the re-runs of three infrastructure-failed jobs into the final table.

Rule: same question, same prompt, same tier. A job that hit a rate limit or a
dropped connection is retried and its successful retry replaces the error row.
Nothing else in the table is touched.
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, "runs", *a)

base = [json.loads(l) for l in open(P("bench_final.jsonl"), encoding="utf-8") if l.strip()]
re_rec = [json.loads(l) for l in open(P("rerun_record.jsonl"), encoding="utf-8") if l.strip()]
re_ret = [json.loads(l) for l in open(P("rerun_ret.jsonl"), encoding="utf-8") if l.strip()]
redo = {(r["mode"], r["qid"]): r for r in re_rec + re_ret}

out = []
for r in base:
    k = (r["mode"], r["qid"])
    if k in redo:
        out.append(redo.pop(k))
    else:
        out.append(r)
out.extend(redo.values())          # e.g. the retrieval row that never ran
out.sort(key=lambda r: (r["mode"], r["qid"]))

with open(P("bench_final.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in out:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print("rows:", len(out))
for r in out:
    if str(r.get("detail", "")).startswith("ERROR"):
        print("still error:", r["mode"], r["qid"], r["detail"][:80])
