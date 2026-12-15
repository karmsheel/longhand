import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from longhand.questions import build_questions
for tier in ("voice", "record"):
    p = os.path.join(os.path.dirname(__file__), "..", "corpus", f"{tier}.txt")
    text = open(p, encoding="utf-8").read()
    print(f"=== {tier}: {len(text):,} chars ~{len(text)/3.7/1e6:.2f}M tok")
qs = build_questions(text)
for q in qs:
    print(f"{q.id:20s} {q.kind:7s} {q.gold_text[:110]!r}")
