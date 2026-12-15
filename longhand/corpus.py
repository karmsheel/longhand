"""Turn a store into one readable transcript: the human's turns, and the answers.

Format is deliberately plain — a reader (human or model) can follow it, and it
costs about a quarter of a token per character. Nothing is summarised and no
turn is paraphrased; the only transformations are boundaries (what is a human
turn) and caps on a single oversized paste.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .scaffold import is_game_session, operator_text, tool_diary

HUMAN_CAP = 2500      # chars kept from one human turn
AGENT_CAP = 1500      # chars kept from one agent answer
TOOL_DIARY = True     # keep one line per tool call: what the agent did
TOOL_RESULT_CAP = 0   # chars kept from a tool's output (0 = none; a record pass keeps the head)

_WS = re.compile(r"\n{3,}")


@dataclass
class Turn:
    role: str                 # "H" | "A"
    text: str
    diary: list[str] = field(default_factory=list)


def _clean(s: str) -> str:
    return _WS.sub("\n\n", s.replace("\r\n", "\n")).strip()


def _clip(s: str, cap: int) -> str:
    s = _clean(s)
    if len(s) <= cap:
        return s
    return s[:cap].rstrip() + f" …[+{len(s) - cap:,} chars]"


def turns(session) -> list[Turn]:
    out: list[Turn] = []
    for m in session.messages:
        if m.role == "user":
            text = operator_text(m.content)
            if text:
                out.append(Turn("H", _clip(text, HUMAN_CAP)))
        elif m.role == "assistant":
            diary = tool_diary(m.tool_calls) if TOOL_DIARY else []
            if m.content and m.content.strip():
                out.append(Turn("A", _clip(m.content, AGENT_CAP), diary))
            elif diary:
                # a turn that only called tools: keep what it did, not the payload
                out.append(Turn("A", "", diary))
        elif m.role == "tool" and TOOL_RESULT_CAP:
            text = _clean(m.content)
            if text:
                out.append(Turn("T", _clip(text, TOOL_RESULT_CAP)))
    return out


def session_header(session) -> str:
    t = session.when.strftime("%Y-%m-%d %H:%M")
    bits = [f"# Session {t} · {session.label} · {session.id}"]
    meta = []
    if session.source:
        meta.append(session.source)
    if session.model:
        meta.append(session.model)
    if session.cwd:
        meta.append(session.cwd.replace("\\", "/"))
    if meta:
        bits.append("[" + " · ".join(meta) + "]")
    return "\n".join(bits)


def render_session(session) -> tuple[str, dict]:
    ts = turns(session)
    if not ts:
        return "", {"turns": 0, "human_chars": 0, "agent_chars": 0}
    lines = [session_header(session)]
    h_chars = a_chars = 0
    n_h = n_a = 0
    for t in ts:
        if t.role == "H":
            h_chars += len(t.text)
            n_h += 1
            lines.append("H: " + t.text)
        elif t.role == "T":
            lines.append("→ " + t.text)
        else:
            if t.text:
                a_chars += len(t.text)
                n_a += 1
                lines.append("A: " + t.text)
            for d in t.diary:
                lines.append("~ " + d)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n", {
        "turns": n_h + n_a,
        "human_turns": n_h,
        "agent_turns": n_a,
        "human_chars": h_chars,
        "agent_chars": a_chars,
        "diary_lines": sum(len(t.diary) for t in ts),
    }


@dataclass
class Corpus:
    text: str
    sessions: list[str] = field(default_factory=list)   # ids included, in order
    stats: dict = field(default_factory=dict)

    @property
    def chars(self) -> int:
        return len(self.text)

    def est_tokens(self) -> int:
        """Rough: ~3.7 characters per token on mixed prose/code/log text."""
        return int(self.chars / 3.7)


def build(sessions, include_game: bool = False, tool_cap: int | None = None,
          human_cap: int | None = None, agent_cap: int | None = None) -> Corpus:
    global TOOL_RESULT_CAP, HUMAN_CAP, AGENT_CAP
    if tool_cap is not None:
        TOOL_RESULT_CAP = tool_cap
    if human_cap is not None:
        HUMAN_CAP = human_cap
    if agent_cap is not None:
        AGENT_CAP = agent_cap
    parts: list[str] = []
    kept: list[str] = []
    st = {
        "sessions_seen": len(sessions),
        "sessions_kept": 0,
        "sessions_game_dropped": 0,
        "sessions_empty_dropped": 0,
        "human_turns": 0,
        "agent_turns": 0,
        "human_chars": 0,
        "agent_chars": 0,
        "machine_rows_dropped": 0,
        "raw_chars": 0,
    }
    for s in sessions:
        st["raw_chars"] += sum(len(m.content) for m in s.messages)
        st["machine_rows_dropped"] += sum(
            1 for m in s.messages if m.role == "user" and operator_text(m.content) is None
        )
        if not include_game and is_game_session(s):
            st["sessions_game_dropped"] += 1
            continue
        text, info = render_session(s)
        if not text:
            st["sessions_empty_dropped"] += 1
            continue
        parts.append(text)
        kept.append(s.id)
        st["sessions_kept"] += 1
        st["human_turns"] += sum(1 for line in text.splitlines() if line.startswith("H: "))
        st["agent_turns"] += sum(1 for line in text.splitlines() if line.startswith("A: "))
        st["human_chars"] += info["human_chars"]
        st["agent_chars"] += info["agent_chars"]
    text = "\n".join(parts)
    st["corpus_chars"] = len(text)
    st["corpus_tokens_est"] = int(len(text) / 3.7)
    st["ratio_vs_raw"] = round(st["corpus_chars"] / st["raw_chars"], 4) if st["raw_chars"] else 0
    return Corpus(text=text, sessions=kept, stats=st)
