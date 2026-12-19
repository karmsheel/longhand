"""Multi-agent and journal log adapters returning longhand.store.Session records.

Supported sources (Python standard library only):
  hermes    — Hermes Agent SQLite state.db
  claude    — Claude Code JSONL transcripts (~/.claude/projects/**/*.jsonl)
  codex     — OpenAI Codex CLI JSONL sessions (~/.codex/sessions/**/*.jsonl)
  opencode  — OpenCode SQLite database (~/.local/share/opencode/opencode.db)
  markdown  — Any folder of .md / .txt files (journals, Obsidian vaults, logs)
  all       — Auto-discover and merge every installed agent store chronologically
"""
from __future__ import annotations

import glob
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Iterable

from .store import Message, Session, Store, default_db

_ISO_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_CLAUDE_NOISE = re.compile(
    r"<(?:local-command-caveat|local-command-stdout|command-name|command-message|command-args|"
    r"system-reminder|user-prompt-submit-hook)[^>]*>.*?</(?:local-command-caveat|local-command-stdout|"
    r"command-name|command-message|command-args|system-reminder|user-prompt-submit-hook)>",
    re.S | re.I,
)
_CODEX_NOISE = re.compile(
    r"<(?:environment_context|permissions instructions|INSTRUCTIONS|turn_aborted)[^>]*>.*?"
    r"</(?:environment_context|permissions instructions|INSTRUCTIONS|turn_aborted)>",
    re.S | re.I,
)


def _parse_ts(val, fallback: float = 0.0) -> float:
    if val is None:
        return fallback
    if isinstance(val, (int, float)):
        v = float(val)
        return v / 1000.0 if v > 1e12 else v
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return fallback
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(s).timestamp()
        except ValueError:
            pass
    return fallback


def _pack_calls(calls: list[tuple[str, object]]) -> str | None:
    if not calls:
        return None
    packed = []
    for name, args in calls:
        if isinstance(args, str):
            arg_str = args
        else:
            try:
                arg_str = json.dumps(args, ensure_ascii=False)
            except Exception:
                arg_str = str(args)
        packed.append({"function": {"name": name, "arguments": arg_str}})
    return json.dumps(packed, ensure_ascii=False)


def _clean_title(text: str | None, fallback: str = "untitled") -> str:
    if not text:
        return fallback
    s = " ".join(text.strip().split())
    return (s[:72] + "…") if len(s) > 72 else (s or fallback)


def _safe_id(prefix: str, raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw.strip()).strip("_")
    return f"{prefix}_{clean}" if prefix else clean


# ---------- Hermes ----------

def load_hermes(path: str | None = None) -> list[Session]:
    db_path = path or default_db()
    if not os.path.exists(db_path):
        return []
    with Store(db_path) as st:
        return st.sessions()


# ---------- Claude Code ----------

def default_claude_dir() -> str:
    return os.environ.get("CLAUDE_PROJECTS_DIR", os.path.join(os.path.expanduser("~"), ".claude", "projects"))


def _claude_files(path: str | None) -> list[str]:
    root = path or default_claude_dir()
    if not os.path.exists(root):
        return []
    if os.path.isfile(root):
        return [root]
    return sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True))


def _strip_claude_noise(text: str) -> str:
    return _CLAUDE_NOISE.sub("", text).strip()


def load_claude(path: str | None = None) -> list[Session]:
    sessions: list[Session] = []
    for fp in _claude_files(path):
        if os.path.basename(fp).startswith("agent-"):
            continue
        fallback_ts = os.path.getmtime(fp)
        sid = None
        title = None
        cwd = None
        model = None
        started_at = None
        msgs: list[Message] = []
        idx = 0
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if obj.get("isSidechain"):
                        continue
                    t = obj.get("type")
                    if not sid and obj.get("sessionId"):
                        sid = str(obj["sessionId"])
                    if not cwd and obj.get("cwd"):
                        cwd = str(obj["cwd"])
                    if t == "ai-title" and obj.get("aiTitle"):
                        title = str(obj["aiTitle"])
                    ts = _parse_ts(obj.get("timestamp"), fallback_ts)
                    if t in ("user", "assistant") and started_at is None:
                        started_at = ts

                    msg = obj.get("message")
                    if not isinstance(msg, dict):
                        continue
                    if t == "user":
                        content = msg.get("content")
                        if isinstance(content, str):
                            cleaned = _strip_claude_noise(content)
                            if cleaned:
                                idx += 1
                                msgs.append(Message(idx, "user", cleaned, None, ts))
                        elif isinstance(content, list):
                            text_parts: list[str] = []
                            for block in content:
                                if not isinstance(block, dict):
                                    continue
                                bt = block.get("type")
                                if bt == "text" and block.get("text"):
                                    cleaned = _strip_claude_noise(str(block["text"]))
                                    if cleaned:
                                        text_parts.append(cleaned)
                                elif bt == "tool_result":
                                    rc = block.get("content")
                                    if isinstance(rc, list):
                                        rc_text = "\n".join(
                                            str(b.get("text", "")) for b in rc if isinstance(b, dict)
                                        ).strip()
                                    else:
                                        rc_text = str(rc or "").strip()
                                    if rc_text:
                                        idx += 1
                                        msgs.append(Message(idx, "tool", rc_text, None, ts))
                            if text_parts:
                                idx += 1
                                msgs.append(Message(idx, "user", "\n".join(text_parts), None, ts))
                    elif t == "assistant":
                        if not model and msg.get("model"):
                            model = str(msg["model"])
                        content = msg.get("content")
                        text_parts = []
                        calls: list[tuple[str, object]] = []
                        if isinstance(content, str):
                            if content.strip():
                                text_parts.append(content.strip())
                        elif isinstance(content, list):
                            for block in content:
                                if not isinstance(block, dict):
                                    continue
                                bt = block.get("type")
                                if bt == "text" and block.get("text"):
                                    text_parts.append(str(block["text"]).strip())
                                elif bt == "tool_use":
                                    calls.append((str(block.get("name") or "tool"), block.get("input") or {}))
                        if text_parts or calls:
                            idx += 1
                            msgs.append(Message(idx, "assistant", "\n".join(text_parts), None, ts, _pack_calls(calls)))
        except OSError:
            continue
        if not msgs:
            continue
        if not title:
            first_u = next((m.content for m in msgs if m.role == "user"), None)
            title = _clean_title(first_u, os.path.splitext(os.path.basename(fp))[0])
        raw_sid = sid or os.path.splitext(os.path.basename(fp))[0]
        sessions.append(
            Session(
                id=_safe_id("claude", raw_sid[:24]),
                started_at=started_at or fallback_ts,
                title=_clean_title(title),
                model=model,
                cwd=cwd,
                source="claude-code",
                messages=msgs,
            )
        )
    return sorted(sessions, key=lambda s: s.started_at)


# ---------- Codex CLI ----------

def default_codex_dir() -> str:
    return os.environ.get("CODEX_SESSIONS_DIR", os.path.join(os.path.expanduser("~"), ".codex", "sessions"))


def _codex_files(path: str | None) -> list[str]:
    root = path or default_codex_dir()
    if not os.path.exists(root):
        return []
    if os.path.isfile(root):
        return [root]
    return sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True))


def _codex_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return ""


def _strip_codex_noise(text: str) -> str:
    text = _CODEX_NOISE.sub("", text).strip()
    if text.startswith("# AGENTS.md instructions for "):
        return ""
    return text


def load_codex(path: str | None = None) -> list[Session]:
    sessions: list[Session] = []
    for fp in _codex_files(path):
        fallback_ts = os.path.getmtime(fp)
        sid = None
        cwd = None
        model = None
        started_at = None
        msgs: list[Message] = []
        idx = 0
        seen_user_texts: set[str] = set()
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    t = obj.get("type")
                    ts = _parse_ts(obj.get("timestamp"), fallback_ts)
                    p = obj.get("payload")
                    if not isinstance(p, dict):
                        continue
                    if t == "session_meta":
                        sid = str(p.get("session_id") or p.get("id") or sid or "")
                        cwd = p.get("cwd") or cwd
                        started_at = _parse_ts(p.get("timestamp"), ts)
                    elif t == "turn_context":
                        model = p.get("model") or model
                        cwd = p.get("cwd") or cwd
                    elif t == "response_item":
                        pt = p.get("type")
                        if pt == "message":
                            role = p.get("role")
                            if role not in ("user", "assistant"):
                                continue
                            raw_text = _codex_text(p.get("content"))
                            text = _strip_codex_noise(raw_text) if role == "user" else raw_text.strip()
                            if not text:
                                continue
                            if role == "user":
                                seen_user_texts.add(text[:120])
                            if started_at is None:
                                started_at = ts
                            idx += 1
                            msgs.append(Message(idx, role, text, None, ts))
                        elif pt in ("function_call", "custom_tool_call"):
                            name = str(p.get("name") or "tool")
                            args = p.get("arguments") or p.get("input") or ""
                            idx += 1
                            msgs.append(Message(idx, "assistant", "", None, ts, _pack_calls([(name, args)])))
                        elif pt in ("function_call_output", "custom_tool_call_output"):
                            out = str(p.get("output") or "").strip()
                            if out:
                                idx += 1
                                msgs.append(Message(idx, "tool", out, None, ts))
                    elif t == "event_msg":
                        pt = p.get("type")
                        if pt == "user_message":
                            um = _strip_codex_noise(str(p.get("message") or ""))
                            if um and um[:120] not in seen_user_texts:
                                seen_user_texts.add(um[:120])
                                idx += 1
                                msgs.append(Message(idx, "user", um, None, ts))
                        elif pt == "task_complete":
                            last_msg = str(p.get("last_agent_message") or "").strip()
                            if last_msg and not any(m.role == "assistant" and m.content == last_msg for m in msgs[-3:]):
                                idx += 1
                                msgs.append(Message(idx, "assistant", last_msg, None, ts))
        except OSError:
            continue
        if not msgs:
            continue
        first_u = next((m.content for m in msgs if m.role == "user"), None)
        raw_sid = sid or os.path.splitext(os.path.basename(fp))[0]
        sessions.append(
            Session(
                id=_safe_id("codex", raw_sid[:24]),
                started_at=started_at or fallback_ts,
                title=_clean_title(first_u, "codex session"),
                model=model,
                cwd=cwd,
                source="codex",
                messages=msgs,
            )
        )
    return sorted(sessions, key=lambda s: s.started_at)


# ---------- OpenCode ----------

def default_opencode_db() -> str:
    return os.environ.get(
        "OPENCODE_DB",
        os.path.join(os.path.expanduser("~"), ".local", "share", "opencode", "opencode.db"),
    )


def load_opencode(path: str | None = None) -> list[Session]:
    db_path = path or default_opencode_db()
    if not os.path.exists(db_path):
        return []
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        s_rows = con.execute(
            "select id, title, directory, model, time_created from session order by time_created"
        ).fetchall()
        m_rows = con.execute(
            "select id, session_id, time_created, data from message order by time_created, id"
        ).fetchall()
        p_rows = con.execute(
            "select message_id, data from part order by time_created, id"
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()

    parts_by_msg: dict[str, list[dict]] = {}
    for pr in p_rows:
        try:
            parts_by_msg.setdefault(pr["message_id"], []).append(json.loads(pr["data"]))
        except Exception:
            continue

    by_sid: dict[str, Session] = {}
    out: list[Session] = []
    for sr in s_rows:
        sess = Session(
            id=_safe_id("opencode", str(sr["id"])[:24]),
            started_at=_parse_ts(sr["time_created"]),
            title=_clean_title(sr["title"], "opencode session"),
            model=sr["model"],
            cwd=sr["directory"],
            source="opencode",
            messages=[],
        )
        by_sid[sr["id"]] = sess
        out.append(sess)

    idx = 0
    for mr in m_rows:
        sess = by_sid.get(mr["session_id"])
        if sess is None:
            continue
        try:
            mdata = json.loads(mr["data"])
        except Exception:
            continue
        role = mdata.get("role")
        if role not in ("user", "assistant"):
            continue
        if not sess.model and mdata.get("modelID"):
            sess.model = str(mdata["modelID"])
        ts = _parse_ts(mr["time_created"])
        texts: list[str] = []
        calls: list[tuple[str, object]] = []
        tool_outputs: list[str] = []
        for part in parts_by_msg.get(mr["id"], []):
            pt = part.get("type")
            if pt == "text" and part.get("text"):
                texts.append(str(part["text"]).strip())
            elif pt in ("tool", "tool-invocation"):
                tname = str(part.get("tool") or part.get("toolName") or "tool")
                state = part.get("state") if isinstance(part.get("state"), dict) else {}
                calls.append((tname, state.get("input") or part.get("args") or {}))
                if state.get("output"):
                    tool_outputs.append(str(state["output"]).strip())
        if texts or calls:
            idx += 1
            sess.messages.append(Message(idx, role, "\n".join(texts), None, ts, _pack_calls(calls)))
        for to in tool_outputs:
            idx += 1
            sess.messages.append(Message(idx, "tool", to, None, ts))

    return [s for s in out if s.messages]


# ---------- Markdown / Journal folders ----------

def load_markdown(path: str) -> list[Session]:
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"markdown path not found: {path}")
    files: list[str] = []
    if os.path.isfile(path):
        files = [path]
    else:
        for ext in ("*.md", "*.txt"):
            files.extend(glob.glob(os.path.join(path, "**", ext), recursive=True))
    sessions: list[Session] = []
    for i, fp in enumerate(sorted(set(files)), 1):
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                raw = f.read().strip()
        except OSError:
            continue
        if not raw:
            continue
        rel = os.path.relpath(fp, path) if os.path.isdir(path) else os.path.basename(fp)
        m = _ISO_DATE.search(rel) or _ISO_DATE.search(raw[:200])
        if m:
            try:
                ts = datetime.fromisoformat(m.group(1)).replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                ts = os.path.getmtime(fp)
        else:
            ts = os.path.getmtime(fp)
        stem = os.path.splitext(rel)[0].replace("\\", "/")
        sessions.append(
            Session(
                id=_safe_id("note", f"{i:04d}_{os.path.basename(stem)[:24]}"),
                started_at=ts,
                title=_clean_title(stem),
                model=None,
                cwd=os.path.dirname(os.path.abspath(fp)),
                source="journal",
                messages=[Message(1, "user", raw, None, ts)],
            )
        )
    return sorted(sessions, key=lambda s: s.started_at)


# ---------- Unified loader ----------

SOURCES = ("hermes", "claude", "codex", "opencode", "markdown", "all")


def load_sessions(source: str = "hermes", path: str | None = None) -> tuple[list[Session], dict[str, int]]:
    """Load sessions from one named source or merge all detected local stores."""
    if source == "hermes":
        ss = load_hermes(path)
        return ss, {"hermes": len(ss)}
    if source == "claude":
        ss = load_claude(path)
        return ss, {"claude": len(ss)}
    if source == "codex":
        ss = load_codex(path)
        return ss, {"codex": len(ss)}
    if source == "opencode":
        ss = load_opencode(path)
        return ss, {"opencode": len(ss)}
    if source == "markdown":
        if not path:
            raise ValueError("--path is required for --source markdown")
        ss = load_markdown(path)
        return ss, {"markdown": len(ss)}
    if source == "all":
        counts: dict[str, int] = {}
        merged: list[Session] = []
        for name, fn in (
            ("hermes", load_hermes),
            ("claude", load_claude),
            ("codex", load_codex),
            ("opencode", load_opencode),
        ):
            ss = fn(None)
            counts[name] = len(ss)
            merged.extend(ss)
        merged.sort(key=lambda s: s.started_at)
        return merged, counts
    raise ValueError(f"unknown source {source!r}; pick one of {', '.join(SOURCES)}")
