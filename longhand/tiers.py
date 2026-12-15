"""Build a corpus tier from the store: "voice" or "record".

voice  — what was said: every human turn and agent answer, plus a diary line
         per tool call. Reading this answers "what did I ask for".
record — voice plus the head of every tool output, and longer caps on long
         turns. Every question about what was found, not just asked, needs this.

The static caps in corpus.py stay as defaults; a tier is a named configuration.
"""
from __future__ import annotations

TIERS = {
    "voice":  {"tool_cap": 0,   "human_cap": 2500, "agent_cap": 1500},
    "record": {"tool_cap": 400, "human_cap": 6000, "agent_cap": 3000},
}


def apply(name: str) -> dict:
    if name not in TIERS:
        raise SystemExit(f"unknown tier {name!r}; pick one of {', '.join(TIERS)}")
    return TIERS[name]
