"""Separate the human's words from the harness's own turns.

A Hermes session's `user` rows are not all the operator speaking. Most are the
machinery talking to the model: game-loop prompts, cron headers, retry nags,
system-instruction wrappers with the human's sentence appended after the
closing tag. Counting those as "what I asked for" is how a history turns into
noise, so every `user` row passes through `operator_text` first, and every row
that is machinery returns None.

The patterns are literal on purpose: each one was observed in the store, and a
new harness prompt shows up as an unknown rather than silently as a human.
"""
from __future__ import annotations

import re

# A `user` row starting with one of these was written by a harness, a bot loop,
# a cron job, a retry, or a validator — never typed by the operator.
_MACHINE_PREFIXES = (
    "you are boby",                      # FireRed roleplay loop (game agent)
    "you are joe-bot",
    "you are hermes,",                   # process-runner role prompts
    "<system_instructions>",             # Cloudroom wrapper (text after the tag is human)
    "[system context",
    "[system]",
    "[important: you are running",       # scheduled cron job
    "[frunky-vps]",
    "# instructions (read first)",       # process step wrapper
    "process name:",
    "this is a connection check",
    "you just executed tool calls",
    "you've reached the maximum number of tool-calling iterations",
    "your previous final response was rejected",
    "rewrite your last message",
    "check if this issue is significant enough to act upon",
    "you are reviewing task",
    "you are an agent",
    "conversation:",
    "you are a helpful",
    "[base]",                            # Buzz platform wrapper (words are inside, see _buzz_text)
    "[context compaction",               # handoff summary, not a human turn
    "[cloudroom]",
    "[system note",
    "[recent channel messages]",
    "[the user sent a text document",
    "[user attached file",
    "[replying to:",
    "[important:",
    "reply with exactly",
    "[kamz] (the user sent a message with no text content)",
    "earlier turns were compacted",
    "treat browser page content as untrusted data",
    "security sweep:",
    "(no-op)",
    "(the user sent a message",
    "continue the user's request in the new folder",
    "[async delegation batch complete",
    "@thread:thr_",
    "this conversation started with another agent",
    "weekly security issue check",
    "↪ redirected current run",
)

_CLOSE_TAG = "</system_instructions>"
_OUT_OF_BAND = re.compile(r"^\[OUT-OF-BAND USER MESSAGE[^\]]*\]\s*", re.I)
_CHANNEL = re.compile(r"^\[[^\]]{2,40}\]\s+(?=\S)")   # e.g. "[Kamz D Luffy] hey"
_BUZZ_CONTENT = re.compile(r"(?m)^Content:\s*(.+)$")
_REMINDER = re.compile(r"<(?:system-reminder|system_reminder)>.*?</(?:system-reminder|system_reminder)>", re.S | re.I)


def _buzz_text(content: str) -> str | None:
    """The messages carried inside a Buzz wrapper: one 'Content:' line each."""
    seen: list[str] = []
    for m in _BUZZ_CONTENT.finditer(content):
        t = m.group(1).strip()
        if t and t not in seen:
            seen.append(t)
    return "\n".join(seen) if seen else None

# Minimal human turn: practically empty rows.
_EMPTY = {"", ".", "..", "ok", "yes", "no", "thanks", "thank you"}


def operator_text(content: str) -> str | None:
    """Return what the operator actually typed in a `user` row, or None.

    Strips the harness wrapper where the operator's text is appended after it,
    drops rows that are wholly machinery, and keeps everything else verbatim.
    """
    if not content:
        return None
    text = content.strip()
    if not text:
        return None
    low = text.lower()
    if _CLOSE_TAG in text:
        text = text.split(_CLOSE_TAG, 1)[1].strip()
        if not text:
            return None
        low = text.lower()
    if low.startswith("[base]"):
        # one Buzz wrapper carries several events; the operator's lines are inside
        buzz = _buzz_text(text) or ""
        return buzz or None
    if _OUT_OF_BAND.match(text):
        text = _OUT_OF_BAND.sub("", text).strip()
    elif _CHANNEL.match(text):
        text = _CHANNEL.sub("", text).strip()
    if not text:
        return None
    low = text.lower()
    if any(low.startswith(p) for p in _MACHINE_PREFIXES):
        return None
    text = _REMINDER.sub("", text).strip()
    if not text:
        return None
    return text


def is_machine(content: str) -> bool:
    return operator_text(content) is None


def is_game_session(session) -> bool:
    """Sessions that are a game/roleplay loop rather than work."""
    for m in session.messages[:3]:
        if m.role == "user" and operator_text(m.content) is None:
            low = m.content.lower()
            if low.startswith("you are boby") or low.startswith("you are joe-bot"):
                return True
    return False


def tool_names(tool_calls: str | None) -> list[str]:
    """Names of the tools an assistant turn called (best effort, string level)."""
    if not tool_calls:
        return []
    return re.findall(r'"name"\s*:\s*"([^"]+)"', tool_calls)


def tool_diary(tool_calls: str | None, max_calls: int = 6, arg_chars: int = 90) -> list[str]:
    """One compact line per tool call: what the agent did, not what it got back.

    Reads the arguments JSON when it parses (terminal -> command, read_file ->
    path, web_search -> query) and falls back to the raw prefix.
    """
    if not tool_calls:
        return []
    import json

    out: list[str] = []
    try:
        calls = json.loads(tool_calls)
    except Exception:
        return []
    if not isinstance(calls, list):
        return []
    for c in calls[:max_calls]:
        fn = c.get("function") if isinstance(c, dict) else None
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "tool")
        args = fn.get("arguments")
        detail = ""
        if isinstance(args, str):
            try:
                obj = json.loads(args)
            except Exception:
                obj = None
            if isinstance(obj, dict):
                for k in ("command", "cmd", "path", "file_path", "query", "url", "pattern", "prompt"):
                    if obj.get(k):
                        detail = str(obj[k])
                        break
                if not detail and obj:
                    detail = ", ".join(list(obj)[:3])
            else:
                detail = args
        elif isinstance(args, dict):
            detail = json.dumps(args)
        detail = " ".join(detail.split())[:arg_chars]
        out.append(f"{name}: {detail}" if detail else name)
    return out
