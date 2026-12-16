"""Run the question set in every mode and write one row per (mode, question).

Modes
  retrieval — BM25 top-8 passages, the alternative a short-window model has
  voice     — the whole voice tier (~0.8M tokens) in one request
  record    — the whole record tier (~2.4M tokens) in one request

Usage
  python3 -m longhand bench --modes retrieval,voice,record --out runs/bench.jsonl
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import sys
import threading
import time

from . import prompts
from .questions import check_cited, check_scored, build_questions
from .retrieval import Retriever

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _parse_json(text: str) -> tuple[dict, bool]:
    """Pull the JSON object out of a reply, tolerating fences and stray prose."""
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t).strip()
    try:
        return json.loads(t), True
    except Exception:
        pass
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        try:
            return json.loads(m.group(0)), True
        except Exception:
            pass
    return {"answer": text.strip()}, False


def build_jobs(modes: list[str], corpus_path: str, voice_path: str,
               k: int = 8, only: list[str] | None = None) -> list[dict]:
    text = open(corpus_path, encoding="utf-8").read()
    qs = build_questions(text)
    jobs: list[dict] = []
    voice_text = open(voice_path, encoding="utf-8").read() if "voice" in modes else None
    ret = Retriever(text) if "retrieval" in modes else None
    for q in qs:
        if only and q.id not in only:
            continue
        if "retrieval" in modes:
            ctx = ret.context(q.prompt, k=k)
            jobs.append({
                "mode": "retrieval", "qid": q.id,
                "system": prompts.RETRIEVAL_KEY, "user": prompts.retrieval_user(ctx, q.prompt),
                "input_chars": len(ctx), "kind": q.kind, "gold": q.gold_text,
            })
        if "voice" in modes:
            jobs.append({
                "mode": "voice", "qid": q.id,
                "system": prompts.TRANSCRIPT_KEY, "user": prompts.full_user(voice_text, q.prompt),
                "input_chars": len(voice_text), "kind": q.kind, "gold": q.gold_text,
            })
        if "record" in modes:
            jobs.append({
                "mode": "record", "qid": q.id,
                "system": prompts.TRANSCRIPT_KEY, "user": prompts.full_user(text, q.prompt),
                "input_chars": len(text), "kind": q.kind, "gold": q.gold_text,
            })
    return jobs


def grade(job: dict, answer_text: str, corpus_text: str, q_by_id: dict) -> tuple[bool, str]:
    q = q_by_id[job["qid"]]
    if q.kind == "scored":
        return check_scored(q, answer_text)
    return check_cited(q, answer_text, corpus_text)


def run(modes: list[str], out: str, corpus: str | None = None, voice: str | None = None,
        k: int = 8, concurrency: int = 3, only: list[str] | None = None,
        client=None, limit_jobs: int | None = None) -> list[dict]:
    corpus_path = corpus or os.path.join(ROOT, "corpus", "record.txt")
    voice_path = voice or os.path.join(ROOT, "corpus", "voice.txt")
    corpus_text = open(corpus_path, encoding="utf-8").read()
    q_by_id = {q.id: q for q in build_questions(corpus_text)}
    jobs = build_jobs(modes, corpus_path, voice_path, k=k, only=only)
    if limit_jobs:
        jobs = jobs[:limit_jobs]
    if client is None:
        from .savant import Savant
        client = Savant()
    rows: list[dict] = []
    lock = threading.Lock()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    f = open(out, "w", encoding="utf-8", newline="\n")

    def one(job):
        t0 = time.monotonic()
        try:
            rep = client.chat(job["system"], job["user"], max_tokens=32000)
            parsed, ok_json = _parse_json(rep.text)
            answer = str(parsed.get("answer", ""))
            passed, detail = grade(job, answer, corpus_text, q_by_id)
            row = {**{k2: job[k2] for k2 in ("mode", "qid", "input_chars", "kind", "gold")},
                   "passed": passed, "detail": detail, "answer": answer[:1200],
                   "citations": parsed.get("citations") or [], "confidence": parsed.get("confidence"),
                   "how": str(parsed.get("how", ""))[:300], "json_ok": ok_json,
                   "usage": rep.usage, "seconds": rep.seconds, "finish": rep.finish_reason}
        except Exception as e:  # a failed call is a failed answer, recorded not hidden
            row = {**{k2: job[k2] for k2 in ("mode", "qid", "input_chars", "kind", "gold")},
                   "passed": False, "detail": f"ERROR {type(e).__name__}: {e}", "answer": "",
                   "citations": [], "seconds": round(time.monotonic() - t0, 1), "usage": {}}
        with lock:
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            done = len(rows)
            print(f"[{done}/{len(jobs)}] {row['mode']:9s} {row['qid']:18s} " +
                  ("PASS" if row["passed"] else "fail") + f" {row.get('seconds','?')}s", flush=True)
        return row

    with cf.ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        list(ex.map(one, jobs))
    f.close()
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="longhand bench")
    ap.add_argument("--modes", default="retrieval,voice,record")
    ap.add_argument("--out", default=os.path.join(ROOT, "runs", "bench.jsonl"))
    ap.add_argument("--corpus", default=None)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--only", default=None, help="comma-separated question ids")
    ap.add_argument("--limit-jobs", type=int, default=None)
    a = ap.parse_args(argv)
    run(a.modes.split(","), a.out, a.corpus, a.voice, a.k, a.concurrency,
        a.only.split(",") if a.only else None, limit_jobs=a.limit_jobs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
