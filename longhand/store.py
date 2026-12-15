"""Read Hermes Agent's state.db (sessions + messages) as plain records.

Read-only, sqlite3 from the standard library.
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Message:
    id: int
    role: str
    content: str
    tool_name: str | None
    timestamp: float | None
    tool_calls: str | None = None


@dataclass
class Session:
    id: str
    started_at: float
    title: str | None
    model: str | None
    cwd: str | None
    source: str | None
    messages: list[Message] = field(default_factory=list)

    @property
    def when(self) -> datetime:
        return datetime.fromtimestamp(self.started_at, tz=timezone.utc).astimezone()

    @property
    def label(self) -> str:
        return self.title or "untitled"


def default_db() -> str:
    return os.environ.get(
        "HERMES_STATE_DB",
        os.path.join(os.path.expanduser("~"), "AppData", "Local", "hermes", "state.db"),
    )


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or default_db()
        if not os.path.exists(self.path):
            raise FileNotFoundError(f"no Hermes state.db at {self.path}")
        self.con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        self.con.row_factory = sqlite3.Row

    def close(self) -> None:
        self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def sessions(self, active_only: bool = True) -> list[Session]:
        where = "where coalesce(m.active, 1) = 1" if active_only else ""
        rows = self.con.execute(
            f"""
            select s.id, s.started_at, s.title, s.model, s.cwd, s.source
            from sessions s
            where exists (select 1 from messages m where m.session_id = s.id {('and coalesce(m.active,1)=1') if active_only else ''})
            order by s.started_at
            """
        ).fetchall()
        out: list[Session] = []
        for r in rows:
            out.append(
                Session(
                    id=r["id"],
                    started_at=float(r["started_at"]),
                    title=r["title"],
                    model=r["model"],
                    cwd=r["cwd"],
                    source=r["source"],
                )
            )
        msgs = self.con.execute(
            f"""
            select id, session_id, role, coalesce(content, '') as content, tool_name,
                   timestamp, tool_calls
            from messages m {where}
            order by timestamp, id
            """
        ).fetchall()
        by_id = {s.id: s for s in out}
        for m in msgs:
            s = by_id.get(m["session_id"])
            if s is not None:
                s.messages.append(
                    Message(
                        id=m["id"],
                        role=m["role"],
                        content=m["content"],
                        tool_name=m["tool_name"],
                        timestamp=m["timestamp"],
                        tool_calls=m["tool_calls"],
                    )
                )
        return out

    def counts(self) -> dict:
        c = self.con.cursor()
        return {
            "sessions": c.execute("select count(*) from sessions").fetchone()[0],
            "messages": c.execute("select count(*) from messages").fetchone()[0],
            "active_messages": c.execute(
                "select count(*) from messages where coalesce(active,1)=1"
            ).fetchone()[0],
            "chars": c.execute(
                "select coalesce(sum(length(coalesce(content,''))),0) from messages where coalesce(active,1)=1"
            ).fetchone()[0],
        }
