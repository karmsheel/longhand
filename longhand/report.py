"""Summarise runs/*.jsonl into a markdown table and a JSON summary."""
from __future__ import annotations

import argparse
import collections
import json
import os


def summarise(path: str) -> dict:
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    by_mode: dict[str, list] = collections.defaultdict(list)
    for r in rows:
        by_mode[r["mode"]].append(r)
    out = {}
    for mode, rs in by_mode.items():
        scored = [r for r in rs if r.get("kind") == "scored"]
        cited = [r for r in rs if r.get("kind") == "cited"]
        tok_in = sum((r.get("usage") or {}).get("prompt_tokens") or 0 for r in rs)
        tok_out = sum((r.get("usage") or {}).get("completion_tokens") or 0 for r in rs)
        secs = [r.get("seconds") or 0 for r in rs]
        out[mode] = {
            "questions": len(rs),
            "passed": sum(1 for r in rs if r.get("passed")),
            "accuracy": round(sum(1 for r in rs if r.get("passed")) / max(1, len(rs)), 3),
            "scored_passed": sum(1 for r in scored if r.get("passed")),
            "scored_total": len(scored),
            "cited_passed": sum(1 for r in cited if r.get("passed")),
            "cited_total": len(cited),
            "errors": sum(1 for r in rs if str(r.get("detail", "")).startswith("ERROR")),
            "prompt_tokens": tok_in,
            "completion_tokens": tok_out,
            "median_seconds": sorted(secs)[len(secs) // 2] if secs else None,
        }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default="runs/bench.jsonl")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    s = summarise(a.path)
    print(json.dumps(s, indent=2))
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps(s, indent=2))
    rows = [json.loads(l) for l in open(a.path, encoding="utf-8") if l.strip()]
    modes = list(s)
    qids = []
    for r in rows:
        if r["qid"] not in qids:
            qids.append(r["qid"])
    grid = {(r["mode"], r["qid"]): r for r in rows}
    print("\n| question | " + " | ".join(modes) + " |")
    print("|---|" + "---|" * len(modes))
    for q in qids:
        cells = []
        for m in modes:
            r = grid.get((m, q))
            cells.append("—" if not r else ("pass" if r["passed"] else "fail"))
        print(f"| {q} | " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
