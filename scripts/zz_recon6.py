import os, sqlite3, json
rows = [json.loads(l) for l in open(os.path.join(os.path.dirname(__file__), "..", "corpus", "human_turns.jsonl"), encoding="utf-8")]
buzz = [r for r in rows if r["text"].startswith("[Base]")]
print("buzz msgs:", len(buzz))
t = buzz[-1]["text"]
print("HEAD:", repr(t[:120]))
print("TAIL:", repr(t[-700:]))
comp = [r for r in rows if r["text"].startswith("[CONTEXT COMPACTION")]
print("\ncompaction:", len(comp), repr(comp[0]["text"][:300]) if comp else None)
print("\nother bracket-prefixed human turns:")
import collections
c = collections.Counter(r["text"].split("\n")[0][:60] for r in rows if r["text"].startswith("[") or r["text"].startswith("<") or r["text"].startswith("#"))
for k,v in c.most_common(20): print("  ", v, repr(k))
