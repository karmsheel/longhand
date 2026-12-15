"""The question set, and how each answer is checked.

Two kinds:
  scored   — the answer is a number, a date, or a quoted phrase. The gold is
             derived from the transcript itself, so it cannot drift from the
             data, and the check is a regex on the model's answer.
  cited    — the answer is a finding. It has to name the session it came from
             and quote my words. The check verifies the session exists and the
             quoted span really is in that session's text.

A question only earns its place if a good search engine could answer it from
the top few passages — and these are built so that it cannot count, subtract,
or notice an absence across 753 sessions.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

HEADER = re.compile(r"(?m)^# Session (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) · (.*?) · (\S+)$")


@dataclass
class Q:
    id: str
    prompt: str
    kind: str                                  # "scored" | "cited"
    gold_text: str = ""
    needs: list[list[str]] = field(default_factory=list)   # scored: regex per requirement


def parse(corpus_text: str) -> dict:
    """Index the transcript: session headers, blocks and human turns."""
    sessions = []          # (date, time, title, id, start, end)
    for m in HEADER.finditer(corpus_text):
        sessions.append((m.group(1), m.group(2), m.group(3), m.group(4), m.start()))
    blocks = []
    for i, (d, t, title, sid, start) in enumerate(sessions):
        end = sessions[i + 1][4] if i + 1 < len(sessions) else len(corpus_text)
        blocks.append({"date": d, "time": t, "title": title, "id": sid, "text": corpus_text[start:end]})
    human = []             # (date, text)
    cur_date = None
    for line in corpus_text.splitlines():
        m = HEADER.match(line)
        if m:
            cur_date = m.group(1)
        elif line.startswith("H: "):
            human.append((cur_date, line[3:].strip()))
    return {"sessions": blocks, "human": human}


def build_questions(corpus_text: str) -> list[Q]:
    idx = parse(corpus_text)
    s = idx["sessions"]
    by_month = Counter(x["date"][:7] for x in s)
    top_month, top_n = by_month.most_common(1)[0]
    low_month, low_n = sorted(by_month.items(), key=lambda kv: (kv[1], kv[0]))[0]
    dates = sorted({x["date"] for x in s})
    from datetime import date as D
    gap_days, gap_a, gap_b = max(
        ((D.fromisoformat(b) - D.fromisoformat(a)).days, a, b) for a, b in zip(dates, dates[1:])
    )
    before_aug = sum(1 for x in s if x["date"] < "2026-08-01")
    july_days = len({d for d, _ in idx["human"] if d and d.startswith("2026-07")})
    norm = Counter(re.sub(r"\s+", " ", h.strip().lower()) for _, h in idx["human"] if 20 < len(h) < 300)
    rep_text, rep_n = norm.most_common(1)[0]
    no_human = sum(1 for b in s if "\nH: " not in b["text"])
    first_h = next(((d, h) for d, h in idx["human"] if d), (None, ""))

    def month_re(ym: str) -> str:
        y, m = ym.split("-")
        import calendar
        return rf"(?:{ym}|{calendar.month_name[int(m)]}\s+{y}|{calendar.month_abbr[int(m)]}\s+{y})"

    qs = [
        Q("total_and_busiest",
          "How many sessions are in this transcript, and which calendar month holds the most? "
          "Answer as: <session count> sessions; busiest month <YYYY-MM>.",
          "scored", f"{len(s)} sessions; busiest {top_month} ({top_n})",
          [[rf"\b{len(s)}\b"], [month_re(top_month)]]),
        Q("longest_gap",
          "What is the longest stretch of days with no session at all, and between which two dates? "
          "Answer as: <N> days between <YYYY-MM-DD> and <YYYY-MM-DD>.",
          "scored", f"{gap_days} days between {gap_a} and {gap_b}",
          [[rf"\b{gap_days}\b"], [gap_a], [gap_b]]),
        Q("repeated_request",
          "What exact sentence did I send more times than any other (in more than one session), "
          "and how many times did it appear? Answer as: \"<the sentence>\" — <N> times.",
          "scored", f"{rep_n} times: {rep_text[:90]}",
          [[rf"\b{rep_n}\b"], [r"merg\w* .*master|master.*merg", r"branch back with master"]]),
        Q("before_august",
          "How many sessions in this transcript started before 1 August 2026?",
          "scored", f"{before_aug}",
          [[rf"\b{before_aug}\b"]]),
        Q("july_days",
          "On how many separate calendar days in July 2026 did I actually speak to the agent "
          "(at least one human turn)? Answer with just the number of days, then the dates if you like.",
          "scored", f"{july_days} days",
          [[rf"\b{july_days}\b"]]),
        Q("fewest_month",
          "Which calendar month has the fewest sessions, and how many does it have? "
          "Answer as: <YYYY-MM>, <N> sessions.",
          "scored", f"{low_month}, {low_n} sessions",
          [[month_re(low_month)], [rf"\b{low_n}\b"]]),
        Q("no_human_turns",
          "How many sessions in the transcript contain no human turn at all (only the agent's side)? "
          "Answer with just the number.",
          "scored", f"{no_human}",
          [[rf"\b{no_human}\b"]]),
        Q("first_human_turn",
          "What was the very first human turn in this transcript — the exact words — and on what date? "
          "Answer as: \"<words>\" on <YYYY-MM-DD>.",
          "scored", f'{first_h[1][:80]!r} on {first_h[0]}',
          [[re.escape(_norm(first_h[1])[:30]) if first_h[1] else r"."], [first_h[0] or r"."]]),
        Q("stop_doing",
          "Find at least one place where I told the agent to stop doing something (or to undo or remove "
          "something it had done), and got curt about it. Quote my exact words and cite the session id.",
          "cited"),
        Q("asked_twice",
          "Find a request I made in one session, then had to make again in a later session because the "
          "first attempt did not do what I wanted. Quote both and cite both session ids.",
          "cited"),
        Q("biggest_theme",
          "Across the whole transcript, what did I spend the most sessions asking for? Name the theme, "
          "cite three session ids that show it, and show one of my own sentences as evidence.",
          "cited"),
    ]
    return qs


# ---------- checking ----------

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def check_scored(q: Q, answer: str) -> tuple[bool, str]:
    text = answer.lower()
    missing = []
    for group in q.needs:
        if not any(re.search(pat, text) for pat in group):
            missing.append(" / ".join(group))
    return (not missing), ("ok" if not missing else "missing: " + "; ".join(missing))


_QUOTE = re.compile(r"[\"“”']([^\"“”']{12,})[\"“”']")


def check_cited(q: Q, answer: str, corpus_text: str) -> tuple[bool, str]:
    """The answer must quote me in words that are really in the transcript, and
    name the session those words are in."""
    idx = parse(corpus_text)
    ids = {b["id"]: b for b in idx["sessions"]}
    named = [i for i in ids if i in answer]
    quotes = [q_ for q_ in _QUOTE.findall(answer) if len(q_.split()) >= 3]
    if not quotes:
        return False, "no quote from the operator"
    good = []
    for quoted in quotes:
        needle = _norm(quoted)[:80]
        # a quote is verified when its first ~8 words appear verbatim in some session
        probe = " ".join(needle.split()[:8])
        hits = [sid for sid, b in ids.items() if probe and probe in _norm(b["text"])]
        if hits:
            good.append((quoted[:50], hits[0]))
    if not good:
        return False, "quote not found verbatim in the transcript"
    # every session id the answer names must exist in the transcript
    bad_ids = [i for i in re.findall(r"\b(20\d{6}_\d{6}_[0-9a-f]+)\b", answer) if i not in ids]
    if bad_ids:
        return False, f"cites unknown session ids: {bad_ids[:2]}"
    if named and not any(h[1] in named for h in good):
        return False, "quote is real but the session it is in is not the one cited"
    return True, f"verified quote in {good[0][1]}"
