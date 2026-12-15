import json, os, re, collections
p = os.path.join(os.path.dirname(__file__), "..", "corpus", "human_turns.jsonl")
rows = [json.loads(l) for l in open(p, encoding="utf-8")]
print("human turns", len(rows))
def norm(t): return re.sub(r"\s+", " ", t.strip().lower())
dups = collections.defaultdict(list)
for r in rows:
    if 20 < len(r["text"]) < 300:
        dups[norm(r["text"])].append(r)
print("\nrepeated requests (same text, different sessions/dates):")
n = 0
for k, v in sorted(dups.items(), key=lambda kv: -len(kv[1])):
    dates = sorted({x["at"][:10] for x in v})
    if len(dates) > 1 and n < 25:
        print(f"  {len(v)}x {dates[:5]} :: {k[:110]}")
        n += 1
# retry/fallback language
for pat in ["you didn", "still not", "again", "not seeing", "failed", "broken", "didn't", "i told you", "as i said"]:
    hits = [r for r in rows if pat in r["text"].lower()]
    print(f"\n'{pat}': {len(hits)}")
    for h in hits[:4]:
        print("   ", h["at"][:16], h["text"][:110].replace("\n", " "))
