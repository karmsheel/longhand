"""Single-call long-context Agent Autopsy & Pattern Miner + zero-trust citation verifier.

Feeds an entire multi-month agent history (1M–3M+ tokens) into one SubQ Savant
request to mine:
  1. Recurring friction loops (corrections / undo moments repeated across sessions)
  2. Abandoned or unresolved threads
  3. Contradictions & preference drift over time
  4. Workflow blind spots (manual chores repeated across months)
  5. A compiled AGENTS.md / CLAUDE.md rules patch backed by session citations

Every quoted receipt is verified verbatim against the raw transcript on disk.
Optionally runs the identical autopsy prompt on BM25 top-k passages so the
report shows, side by side, what retrieval missed.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from datetime import date as _date

from .bench import ROOT, _parse_json
from .questions import HEADER, parse
from .retrieval import Retriever

AUTOPSY_SCHEMA_DESC = """Reply with ONE valid JSON object and nothing else (no markdown fences, no commentary outside JSON):
{
  "headline": "<one punchy, concrete sentence summarizing the single biggest pattern across this entire history>",
  "executive_summary": "<3-4 plain, direct sentences summarizing how this operator works with agents and where the biggest leverage is>",
  "friction_loops": [
    {
      "id": "loop_1",
      "title": "<short concrete name of the recurring failure or correction>",
      "severity": "high" | "medium" | "low",
      "occurrences_est": "<e.g. '6+ sessions across May-Dec'>",
      "summary": "<2-3 plain sentences explaining what keeps going wrong and why>",
      "proposed_rule": "<one crisp imperative rule for AGENTS.md that prevents this loop>",
      "evidence": [
        {"session_id": "<exact session id from # Session header>", "date": "YYYY-MM-DD", "quote": "<EXACT verbatim 6-25 word substring copied character-for-character from that session>"}
      ]
    }
  ],
  "abandoned_threads": [
    {
      "id": "abandoned_1",
      "title": "<project, feature, or ask that started and quietly stalled>",
      "last_seen": "YYYY-MM-DD",
      "summary": "<1-2 sentences on what started and where it stopped>",
      "evidence": [
        {"session_id": "<exact session id>", "date": "YYYY-MM-DD", "quote": "<EXACT verbatim 6-25 word substring from that session>"}
      ]
    }
  ],
  "contradictions_and_drift": [
    {
      "id": "drift_1",
      "title": "<short name of preference, tool, or architecture reversal>",
      "early_stance": "<what the operator wanted earlier>",
      "later_stance": "<how it changed or conflicted later>",
      "evidence": [
        {"session_id": "<exact session id>", "date": "YYYY-MM-DD", "quote": "<EXACT verbatim 6-25 word substring from that session>"}
      ]
    }
  ],
  "blind_spots": [
    {
      "id": "blind_1",
      "title": "<recurring manual chore, prompt habit, or workflow bottleneck>",
      "summary": "<2 sentences on the pattern and the concrete tool/skill/habit that fixes it>",
      "evidence": [
        {"session_id": "<exact session id>", "date": "YYYY-MM-DD", "quote": "<EXACT verbatim 6-25 word substring from that session>"}
      ]
    }
  ],
  "agents_md_patch": {
    "filename": "AGENTS.md",
    "intro": "<one-sentence header explaining this ruleset was compiled from the operator's full agent history>",
    "sections": [
      {
        "heading": "<section title, e.g. Git & Branch Hygiene>",
        "rules": [
          {"rule": "<concrete, enforceable imperative rule>", "why": "<short grounded reason>", "session_ids": ["<exact session id>"]}
        ]
      }
    ]
  }
}"""

FULL_SYSTEM_PROMPT = (
    """You are performing a forensic Agent Autopsy across an operator's COMPLETE multi-month history with AI coding agents.
Every session starts with: # Session <YYYY-MM-DD> <HH:MM> · <title> · <session id>
Lines beginning "H:" are the operator's own typed words.
Lines beginning "A:" are the agent's visible answers.
Lines beginning "~" are tool calls the agent made.
Lines beginning "→" are truncated tool outputs.

Your job is to find CROSS-TEMPORAL PATTERNS that require seeing the entire timeline at once:
- 5 to 7 friction_loops (recurring mistakes, repeated corrections, undo/stop moments across MULTIPLE distinct sessions — prefer loops backed by 2 to 4 distinct sessions across different dates).
- 3 to 5 abandoned_threads (projects, features, or investigations started and left unresolved).
- 3 to 4 contradictions_and_drift (places where instructions, stack choices, or workflow preferences shifted or contradicted each other across months).
- 3 to 4 blind_spots (repeated manual chores or prompting habits that should become a script, skill, or default).
- A practical, opinionated agents_md_patch (3 to 5 sections, 10 to 16 crisp rules total) compiled strictly from the evidence above.

CRITICAL CITATION RULES (EVERY QUOTE IS MACHINE-VERIFIED AGAINST THE TRANSCRIPT):
1. Copy every "quote" CHARACTER-FOR-CHARACTER from the transcript — prefer "H:" (operator) lines when possible. Never paraphrase, never fix typos, never combine two non-adjacent lines into one quote.
2. Copy every "session_id" EXACTLY as written after the final "·" on the "# Session ..." header line.
3. Never invent sessions, quotes, or patterns not present in the transcript. If evidence is thin, include fewer items rather than guessing.
4. Prefer findings that span MULTIPLE distinct sessions and dates — that is the whole point of reading the entire history in one call.
5. Keep each quote concise (8–22 words) and complete the entire JSON object cleanly with all closing braces — never truncate or emit "[truncated]" placeholders.

"""
    + AUTOPSY_SCHEMA_DESC
)

RETRIEVAL_SYSTEM_PROMPT = (
    """You are performing a forensic Agent Autopsy using ONLY the BM25-retrieved passages below (from a much larger history).
Each passage is tagged with its session_id and character offset. Lines beginning "H:" are the operator's words.

Find as many genuine friction_loops, abandoned_threads, contradictions_and_drift, blind_spots, and agents_md_patch rules as these passages actually support.

CRITICAL CITATION RULES (EVERY QUOTE IS MACHINE-VERIFIED AGAINST THE TRANSCRIPT):
1. Use ONLY the passages provided. Do not guess or extrapolate beyond them.
2. Copy every "quote" CHARACTER-FOR-CHARACTER from the passages. Never paraphrase.
3. Copy every "session_id" EXACTLY as shown in the passage header.
4. If the passages do not contain enough evidence for a section, return fewer items (or an empty list).

"""
    + AUTOPSY_SCHEMA_DESC
)

_RETRIEVAL_QUERIES = [
    "stop undo remove dont never again already told you wrong broken",
    "fix again still broken failed error retry loop keep happening",
    "merge rebase push branch git commit conflict reset",
    "abandon todo later unfinished revisit drop pause",
    "instead switch change preference rules instructions agents.md",
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _strip_edge_punct(s: str) -> str:
    return s.strip(" \t\r\n\"'“”‘’`.,;:()[]")


def _extract_snippet(raw_text: str, needle_words: list[str], radius: int = 160) -> str:
    if not needle_words:
        return ""
    pattern = r"\s+".join(re.escape(w) for w in needle_words[:6])
    m = re.search(pattern, raw_text, re.I)
    if not m:
        return ""
    start = max(0, m.start() - radius)
    end = min(len(raw_text), m.end() + radius)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(raw_text) else ""
    return prefix + raw_text[start:end].strip() + suffix


def corpus_summary(corpus_text: str) -> dict:
    """Deterministic telemetry computed directly from the transcript."""
    idx = parse(corpus_text)
    sessions = idx["sessions"]
    by_month = collections.Counter(s["date"][:7] for s in sessions)
    sources = collections.Counter()
    for s in sessions:
        lines = s["text"].splitlines()
        if len(lines) > 1 and lines[1].startswith("[") and lines[1].endswith("]"):
            src = lines[1][1:-1].split(" · ")[0].strip()
            sources[src] += 1
        else:
            sources["unknown"] += 1
    dates = sorted({s["date"] for s in sessions})
    span_days = 0
    if len(dates) >= 2:
        try:
            span_days = (_date.fromisoformat(dates[-1]) - _date.fromisoformat(dates[0])).days
        except ValueError:
            span_days = 0
    return {
        "sessions": len(sessions),
        "human_turns": len(idx["human"]),
        "chars": len(corpus_text),
        "est_tokens": int(len(corpus_text) / 3.7),
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
        "span_days": span_days,
        "monthly_counts": sorted(by_month.items()),
        "sources": dict(sources.most_common()),
    }


def _match_quote_in_text(quote: str, norm_text: str) -> tuple[bool, list[str]]:
    cleaned = _strip_edge_punct(_norm(quote))
    words = cleaned.split()
    if len(words) < 3:
        return False, []
    # 1. Exact full normalized substring match
    if cleaned in norm_text:
        return True, words
    # 2. First 6 words verbatim (handles trailing truncation / ellipsis)
    if len(words) >= 6:
        head = " ".join(words[:6])
        if head in norm_text:
            return True, words[:6]
        # 3. Sliding 6-word window (handles leading prefix like "H: " or minor edge trim)
        for i in range(1, min(len(words) - 5, 10)):
            win = " ".join(words[i : i + 6])
            if win in norm_text:
                return True, words[i : i + 6]
    # 4. Strip leading speaker prefix ("h:", "a:") if model copied it
    if words[0] in ("h:", "a:", "~", "→") and len(words) >= 4:
        sub = " ".join(words[1:])
        if sub in norm_text:
            return True, words[1:]
    return False, []


def verify_autopsy(data: dict, corpus_text: str, include_snippets: bool = True) -> dict:
    """Verify every session_id and quote in an autopsy payload against the raw transcript.

    Mutates and returns a structured copy with per-citation verification statuses
    and aggregate audit metrics.
    """
    idx = parse(corpus_text)
    by_id = {b["id"]: b for b in idx["sessions"]}
    norm_by_id = {sid: _norm(b["text"]) for sid, b in by_id.items()}

    counts = {
        "total": 0,
        "verified": 0,
        "wrong_session": 0,
        "unknown_session": 0,
        "unverified": 0,
    }
    verified_sessions: set[str] = set()
    verified_dates: set[str] = set()
    multi_session_loops = 0

    def check_evidence_item(ev: dict) -> dict:
        counts["total"] += 1
        sid = str(ev.get("session_id") or "").strip()
        quote = str(ev.get("quote") or "").strip()
        ev_date = str(ev.get("date") or "").strip()
        out = dict(ev)

        if not quote or len(_strip_edge_punct(quote).split()) < 3:
            counts["unverified"] += 1
            out["status"] = "unverified"
            out["verify_note"] = "quote too short (<3 words)"
            return out

        if sid in by_id:
            ok, matched_words = _match_quote_in_text(quote, norm_by_id[sid])
            if ok:
                counts["verified"] += 1
                verified_sessions.add(sid)
                sess_date = by_id[sid]["date"]
                verified_dates.add(sess_date)
                out["status"] = "verified"
                out["session_date"] = sess_date
                out["session_title"] = by_id[sid]["title"]
                out["verify_note"] = f"verbatim match in {sid}"
                if include_snippets:
                    out["snippet"] = _extract_snippet(by_id[sid]["text"], matched_words)
                return out

        # Not found in the named session: check if quote exists in another session
        for other_sid, ntext in norm_by_id.items():
            ok, matched_words = _match_quote_in_text(quote, ntext)
            if ok:
                counts["wrong_session"] += 1
                out["status"] = "wrong_session"
                out["actual_session_id"] = other_sid
                out["actual_session_date"] = by_id[other_sid]["date"]
                out["verify_note"] = f"quote found verbatim in {other_sid}, not {sid or 'missing id'}"
                if include_snippets:
                    out["snippet"] = _extract_snippet(by_id[other_sid]["text"], matched_words)
                return out

        if sid and sid not in by_id:
            counts["unknown_session"] += 1
            out["status"] = "unknown_session"
            out["verify_note"] = f"session id {sid!r} not in transcript; quote not found"
        else:
            counts["unverified"] += 1
            out["status"] = "unverified"
            out["verify_note"] = "quote not found verbatim in transcript"
        return out

    result = json.loads(json.dumps(data))  # clean deep copy
    for section in ("friction_loops", "abandoned_threads", "contradictions_and_drift", "blind_spots"):
        items = result.get(section)
        if not isinstance(items, list):
            result[section] = []
            continue
        checked_items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            evs = item.get("evidence") if isinstance(item.get("evidence"), list) else []
            checked_evs = [check_evidence_item(e) for e in evs if isinstance(e, dict)]
            item["evidence"] = checked_evs
            v_sids = {e["session_id"] for e in checked_evs if e.get("status") == "verified"}
            item["verified_count"] = sum(1 for e in checked_evs if e.get("status") == "verified")
            item["evidence_count"] = len(checked_evs)
            item["verified_sessions"] = sorted(v_sids)
            if section == "friction_loops" and len(v_sids) >= 2:
                multi_session_loops += 1
            checked_items.append(item)
        result[section] = checked_items

    # Verify session_ids referenced in agents_md_patch
    patch = result.get("agents_md_patch")
    patch_total = 0
    patch_valid = 0
    if isinstance(patch, dict) and isinstance(patch.get("sections"), list):
        for sec in patch["sections"]:
            if not isinstance(sec, dict) or not isinstance(sec.get("rules"), list):
                continue
            for rule in sec["rules"]:
                if not isinstance(rule, dict):
                    continue
                sids = rule.get("session_ids") if isinstance(rule.get("session_ids"), list) else []
                valid_sids = [s for s in sids if s in by_id]
                patch_total += len(sids)
                patch_valid += len(valid_sids)
                rule["valid_session_ids"] = valid_sids
                rule["invalid_session_ids"] = [s for s in sids if s not in by_id]

    sorted_v_dates = sorted(verified_dates)
    v_span_days = 0
    if len(sorted_v_dates) >= 2:
        try:
            v_span_days = (_date.fromisoformat(sorted_v_dates[-1]) - _date.fromisoformat(sorted_v_dates[0])).days
        except ValueError:
            v_span_days = 0

    rate = round(counts["verified"] / counts["total"], 3) if counts["total"] else 0.0
    result["verification"] = {
        **counts,
        "verification_rate": rate,
        "unique_verified_sessions": len(verified_sessions),
        "verified_date_first": sorted_v_dates[0] if sorted_v_dates else None,
        "verified_date_last": sorted_v_dates[-1] if sorted_v_dates else None,
        "verified_span_days": v_span_days,
        "multi_session_verified_loops": multi_session_loops,
        "patch_citations_valid": patch_valid,
        "patch_citations_total": patch_total,
    }
    return result


def render_agents_patch_md(autopsy_payload: dict) -> str:
    """Render the compiled AGENTS.md patch as ready-to-paste Markdown."""
    patch = autopsy_payload.get("agents_md_patch") or {}
    lines = ["# AGENTS.md (Compiled by Longhand Agent Autopsy)", ""]
    intro = patch.get("intro")
    if intro:
        lines.append(f"> {intro}")
        lines.append("")
    meta = autopsy_payload.get("meta") or {}
    v = (autopsy_payload.get("full") or {}).get("verification") or {}
    if meta:
        lines.append(
            f"<!-- Generated from {meta.get('sessions', '?')} sessions "
            f"({meta.get('first_date', '?')} to {meta.get('last_date', '?')}), "
            f"{v.get('verified', 0)}/{v.get('total', 0)} verbatim-verified receipts -->"
        )
        lines.append("")
    for sec in patch.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        heading = sec.get("heading") or "Rules"
        lines.append(f"## {heading}")
        lines.append("")
        for r in sec.get("rules") or []:
            if not isinstance(r, dict):
                continue
            rule_txt = str(r.get("rule") or "").strip()
            why = str(r.get("why") or "").strip()
            sids = r.get("valid_session_ids") or r.get("session_ids") or []
            cite = f" _(evidence: {', '.join(f'`{s}`' for s in sids[:4])})_" if sids else ""
            if why:
                lines.append(f"- **{rule_txt}** — {why}{cite}")
            else:
                lines.append(f"- **{rule_txt}**{cite}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_retrieval_context(corpus_text: str, k_per_query: int = 4, max_passages: int = 16) -> str:
    """Gather top BM25 passages across diagnostic pattern queries (deduplicated)."""
    ret = Retriever(corpus_text)
    seen: set[tuple[str, int]] = set()
    picked = []
    for q in _RETRIEVAL_QUERIES:
        for p in ret.search(q, k=k_per_query):
            key = (p.session_id, p.start)
            if key not in seen:
                seen.add(key)
                picked.append(p)
            if len(picked) >= max_passages:
                break
        if len(picked) >= max_passages:
            break
    return "\n\n".join(f"[{p.session_id} @{p.start}]\n{p.text}" for p in picked)


def run_autopsy(
    corpus_text: str,
    compare_retrieval: bool = True,
    max_tokens: int = 64000,
    include_snippets: bool = True,
    client=None,
    label: str = "record",
    reasoning_effort: str | None = "medium",
) -> dict:
    """Run full-context Savant autopsy (and optional BM25 retrieval ablation)."""
    if client is None:
        from .savant import Savant
        client = Savant()

    meta = corpus_summary(corpus_text)
    meta["label"] = label

    user_full = (
        f"TRANSCRIPT ({meta['sessions']} sessions, {meta['first_date']} to {meta['last_date']}):\n"
        f"{corpus_text}\n\n"
        "TASK: Perform the complete forensic Agent Autopsy across the entire transcript above. "
        "Every quote must be copied verbatim from the transcript with its exact session_id."
    )
    print(
        f"[longhand] sending full corpus ({len(corpus_text):,} chars, ~{meta['est_tokens']:,} est tokens) to Savant...",
        file=sys.stderr,
        flush=True,
    )
    try:
        rep_full = client.chat(
            FULL_SYSTEM_PROMPT,
            user_full,
            max_tokens=max_tokens,
            stream=True,
            reasoning_effort=reasoning_effort,
        )
    except TypeError:
        rep_full = client.chat(FULL_SYSTEM_PROMPT, user_full, max_tokens=max_tokens)
    parsed_full, ok_json = _parse_json(rep_full.text)
    verified_full = verify_autopsy(parsed_full, corpus_text, include_snippets=include_snippets)
    verified_full["run"] = {
        "mode": "full",
        "json_ok": ok_json,
        "seconds": rep_full.seconds,
        "finish_reason": rep_full.finish_reason,
        "usage": rep_full.usage,
        "input_chars": len(corpus_text),
    }

    payload: dict = {
        "meta": meta,
        "full": verified_full,
        "agents_md_patch": verified_full.get("agents_md_patch") or {},
    }

    if compare_retrieval:
        ctx = build_retrieval_context(corpus_text)
        user_ret = (
            f"RETRIEVED PASSAGES (BM25 top-16 chunks from {meta['sessions']} sessions):\n"
            f"{ctx}\n\n"
            "TASK: Perform the forensic Agent Autopsy using ONLY the retrieved passages above. "
            "Every quote must be copied verbatim with its exact session_id."
        )
        print(
            f"[longhand] sending BM25 retrieval baseline ({len(ctx):,} chars) to Savant...",
            file=sys.stderr,
            flush=True,
        )
        try:
            rep_ret = client.chat(
                RETRIEVAL_SYSTEM_PROMPT,
                user_ret,
                max_tokens=max_tokens,
                stream=True,
                reasoning_effort=reasoning_effort,
            )
        except TypeError:
            rep_ret = client.chat(RETRIEVAL_SYSTEM_PROMPT, user_ret, max_tokens=max_tokens)
        parsed_ret, ok_ret_json = _parse_json(rep_ret.text)
        verified_ret = verify_autopsy(parsed_ret, corpus_text, include_snippets=include_snippets)
        verified_ret["run"] = {
            "mode": "retrieval",
            "json_ok": ok_ret_json,
            "seconds": rep_ret.seconds,
            "finish_reason": rep_ret.finish_reason,
            "usage": rep_ret.usage,
            "input_chars": len(ctx),
        }
        payload["retrieval"] = verified_ret

    return payload


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="longhand autopsy",
        description="Mine recurring friction loops, abandoned threads, and an AGENTS.md patch in one Savant call.",
    )
    ap.add_argument("--corpus", default=None, help="existing rendered transcript file (skips rebuilding from stores)")
    ap.add_argument("--source", default="all", choices=["hermes", "claude", "codex", "opencode", "markdown", "all"])
    ap.add_argument("--path", default=None, help="custom store file/directory for --source")
    ap.add_argument("--tier", default="record", choices=["voice", "record"])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "runs", "autopsy"), help="directory for JSON, HTML, and AGENTS.patch.md")
    ap.add_argument("--no-retrieval", action="store_true", help="skip the BM25 retrieval ablation comparison")
    ap.add_argument("--no-snippets", action="store_true", help="omit surrounding transcript snippets in the report")
    ap.add_argument("--max-tokens", type=int, default=64000)
    ap.add_argument("--reasoning-effort", default="medium", choices=["low", "medium", "high"])
    a = ap.parse_args(argv)

    if a.corpus:
        corpus_text = open(a.corpus, encoding="utf-8").read()
        label = os.path.basename(a.corpus)
    else:
        from . import corpus as corpus_mod
        from .adapters import load_sessions
        from .tiers import apply

        sessions, src_counts = load_sessions(a.source, a.path)
        if not sessions:
            print(f"no sessions found for source={a.source!r}", file=sys.stderr)
            return 1
        c = corpus_mod.build(sessions, **apply(a.tier))
        corpus_text = c.text
        active_srcs = [k for k, v in src_counts.items() if v > 0]
        label = f"{'+'.join(active_srcs)} ({a.tier})"
        print(
            f"[longhand] built corpus: {c.stats['sessions_kept']} sessions from {src_counts}, "
            f"{c.chars:,} chars (~{c.est_tokens():,} est tokens)",
            file=sys.stderr,
            flush=True,
        )

    payload = run_autopsy(
        corpus_text,
        compare_retrieval=not a.no_retrieval,
        max_tokens=a.max_tokens,
        include_snippets=not a.no_snippets,
        label=label,
        reasoning_effort=a.reasoning_effort,
    )

    os.makedirs(a.out_dir, exist_ok=True)
    json_path = os.path.join(a.out_dir, "autopsy.json")
    patch_path = os.path.join(a.out_dir, "AGENTS.patch.md")
    html_path = os.path.join(a.out_dir, "autopsy.html")

    with open(json_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    with open(patch_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(render_agents_patch_md(payload))

    from .html_report import render_html
    with open(html_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(render_html(payload))

    fv = payload["full"]["verification"]
    fu = payload["full"]["run"].get("usage") or {}
    print(f"\nHeadline: {payload['full'].get('headline', '(none)')}")
    print(
        f"Full context : {fu.get('prompt_tokens', 0):,} prompt tokens · "
        f"{payload['full']['run']['seconds']}s · "
        f"{fv['verified']}/{fv['total']} quotes verified ({int(fv['verification_rate']*100)}%) · "
        f"{fv['unique_verified_sessions']} sessions · {fv['multi_session_verified_loops']} multi-session loops"
    )
    if "retrieval" in payload:
        rv = payload["retrieval"]["verification"]
        ru = payload["retrieval"]["run"].get("usage") or {}
        print(
            f"BM25 top-16  : {ru.get('prompt_tokens', 0):,} prompt tokens · "
            f"{payload['retrieval']['run']['seconds']}s · "
            f"{rv['verified']}/{rv['total']} quotes verified ({int(rv['verification_rate']*100)}%) · "
            f"{rv['unique_verified_sessions']} sessions · {rv['multi_session_verified_loops']} multi-session loops"
        )
    print(f"\nWrote:\n  {html_path}\n  {patch_path}\n  {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
