from __future__ import annotations

import argparse
import json
import os
import sys

from . import corpus as corpus_mod
from .adapters import SOURCES, load_sessions
from .store import Store


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="longhand",
        description="Read an agent's whole history in one SubQ Savant request.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("stats", help="size of the history before and after rendering")
    p.add_argument("--source", default="hermes", choices=list(SOURCES), help="agent store or journal folder")
    p.add_argument("--db", default=None, help="alias for --path (Hermes state.db)")
    p.add_argument("--path", default=None, help="path to store file or directory")
    p.add_argument("--out", default=None, help="write the rendered corpus here")
    p.add_argument("--tool-cap", type=int, default=None, help="chars kept from each tool output (0 = none)")
    p.add_argument("--tier", default=None, choices=["voice", "record"], help="named corpus tier")

    sub.add_parser("autopsy", help="mine recurring friction loops, drift, and an AGENTS.md patch", add_help=False)
    sub.add_parser("demo", help="generate a reproducible >1.1M-token synthetic multi-agent transcript", add_help=False)
    sub.add_parser("ask", help="ask the whole record one question", add_help=False)
    sub.add_parser("bench", help="run the 11-question retrieval vs full-context ablation", add_help=False)
    sub.add_parser("report", help="summarise runs/*.jsonl into a table", add_help=False)

    pr = sub.add_parser("render", help="re-render autopsy.html and AGENTS.patch.md from an existing autopsy.json")
    pr.add_argument("json_path", help="path to autopsy.json")
    pr.add_argument("--html", default=None, help="output HTML path (default: alongside JSON)")
    pr.add_argument("--patch", default=None, help="output AGENTS.patch.md path (default: alongside JSON)")

    args, rest = ap.parse_known_args(argv)

    if args.cmd == "autopsy":
        from . import autopsy
        return autopsy.main(rest)
    if args.cmd == "demo":
        from . import demo
        return demo.main(rest)
    if args.cmd == "ask":
        from . import ask
        return ask.main(rest)
    if args.cmd == "bench":
        from . import bench
        return bench.main(rest)
    if args.cmd == "report":
        from . import report
        return report.main(rest)

    if args.cmd == "render":
        from .autopsy import render_agents_patch_md
        from .html_report import render_html

        payload = json.load(open(args.json_path, encoding="utf-8"))
        base = os.path.dirname(os.path.abspath(args.json_path))
        html_out = args.html or os.path.join(base, "autopsy.html")
        patch_out = args.patch or os.path.join(base, "AGENTS.patch.md")
        with open(html_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(render_html(payload))
        with open(patch_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(render_agents_patch_md(payload))
        print(f"wrote {html_out}\nwrote {patch_out}")
        return 0

    if args.cmd == "stats":
        src_path = args.path or args.db
        if args.source == "hermes" and src_path:
            with Store(src_path) as st:
                counts = st.counts()
                sessions = st.sessions()
            src_counts = {"hermes": len(sessions)}
        elif args.source == "hermes":
            with Store(None) as st:
                counts = st.counts()
                sessions = st.sessions()
            src_counts = {"hermes": len(sessions)}
        else:
            sessions, src_counts = load_sessions(args.source, src_path)
            counts = {"sources": src_counts}
        kw = {}
        if args.tier:
            from .tiers import apply
            kw = apply(args.tier)
        if args.tool_cap is not None:
            kw["tool_cap"] = args.tool_cap
        c = corpus_mod.build(sessions, **kw)
        print(json.dumps({"store": counts, "sources": src_counts, **c.stats}, indent=2))
        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, "w", encoding="utf-8", newline="\n") as f:
                f.write(c.text)
            print(f"wrote {args.out} ({c.chars:,} chars)", file=sys.stderr)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
