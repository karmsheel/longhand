"""Ask the whole record one question and print the answer with its citations.

    python3 -m longhand.ask "What did I keep asking for and not get?"
    python3 -m longhand.ask --tier voice "When did I first mention the dashboard?"
"""
from __future__ import annotations

import argparse
import json
import os

from . import prompts
from .bench import _parse_json, ROOT


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="longhand ask")
    ap.add_argument("question")
    ap.add_argument("--tier", default="record", choices=["voice", "record"])
    a = ap.parse_args(argv)
    path = os.path.join(ROOT, "corpus", f"{a.tier}.txt")
    text = open(path, encoding="utf-8").read()
    from .savant import Savant
    rep = Savant().chat(prompts.TRANSCRIPT_KEY, prompts.full_user(text, a.question), max_tokens=32000)
    parsed, ok = _parse_json(rep.text)
    print(json.dumps(parsed, indent=2, ensure_ascii=False))
    print(f"\n[{a.tier}: {len(text):,} chars, {rep.usage.get('prompt_tokens', 0):,} prompt tokens, "
          f"{rep.seconds}s, finish={rep.finish_reason}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
