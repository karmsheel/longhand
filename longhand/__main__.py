from __future__ import annotations

import argparse
import json
import os
import sys

from . import corpus as corpus_mod
from .store import Store


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="longhand", description="Read an agent's whole history in one request.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("stats", help="size of the history before and after rendering")
    p.add_argument("--db", default=None)
    p.add_argument("--out", default=None, help="write the rendered corpus here")
    p.add_argument("--tool-cap", type=int, default=None, help="chars kept from each tool output (0 = none)")
    p.add_argument("--tier", default=None, choices=["voice", "record"], help="named corpus tier")

    args = ap.parse_args(argv)

    if args.cmd == "stats":
        with Store(args.db) as st:
            counts = st.counts()
            sessions = st.sessions()
        kw = {}
        if args.tier:
            from .tiers import apply
            kw = apply(args.tier)
        if args.tool_cap is not None:
            kw["tool_cap"] = args.tool_cap
        c = corpus_mod.build(sessions, **kw)
        print(json.dumps({"store": counts, **c.stats}, indent=2))
        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, "w", encoding="utf-8", newline="\n") as f:
                f.write(c.text)
            print(f"wrote {args.out} ({c.chars:,} chars)", file=sys.stderr)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
