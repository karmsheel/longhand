"""Prompts. The same instructions in every mode; only the evidence differs."""
from __future__ import annotations

FORMAT = (
    'Reply with ONE JSON object and nothing else: '
    '{"answer": "<the answer, in the format the question asks for>", '
    '"citations": ["<session id>", ...], '
    '"confidence": "high" | "medium" | "low", '
    '"how": "<one short line: where you looked>"}'
)

TRANSCRIPT_KEY = """The transcript below is every session an operator had with his AI agent, in order.
Lines beginning "H:" are the operator's own typed words. "A:" are the agent's visible answers.
Lines beginning "~" are tool calls the agent made (name: the command, path or query).
Lines beginning "→" are the head of a tool's output, truncated.
Every session starts with: # Session <date> <time> · <title> · <session id>

Use only the transcript. If the question cannot be answered from it, say that in "answer" —
do not estimate. Cite the session id(s) the answer rests on.
""" + FORMAT

RETRIEVAL_KEY = """The passages below were retrieved by a keyword search (BM25) from a much larger
transcript of sessions an operator had with his AI agent. Each passage is shown with
the session id it came from and its offset. Lines "H:" are the operator's words.

Use only these passages. If they do not contain the answer, say exactly that in "answer" —
do not estimate, and do not use outside knowledge. Cite the session id(s) used.
""" + FORMAT


def full_user(transcript: str, question: str) -> str:
    return f"TRANSCRIPT:\n{transcript}\n\nQUESTION: {question}"


def retrieval_user(passages: str, question: str) -> str:
    return f"PASSAGES:\n{passages}\n\nQUESTION: {question}"
