"""BM25 retrieval over the same corpus — the alternative a short-window model
needs. Deliberately competent: session-aware chunks, Okapi BM25, top-k with the
whole chunk shown. No strawman.

Chunking keeps session boundaries: each session becomes passages of about
`chunk_chars`, so a retrieved passage still says which session and when.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

_WORD = re.compile(r"[a-z0-9][a-z0-9_'-]+")

_STOP = set("""a an the and or but if then than that this these those of to in on at for from by with without as is are was were be been being it its it's i me my we you your he she they them his her their do does did done have has had not no so up down out about into over after before again very just can could would should will shall may might must there here what which who whom when where why how all any both each few more most other some such only own same too s t don now""".split())


def tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


@dataclass
class Passage:
    session_id: str
    header: str
    text: str
    start: int


def chunk_corpus(text: str, chunk_chars: int = 2400) -> list[Passage]:
    """Cut the corpus along its '# Session' headers, then into passages."""
    out: list[Passage] = []
    parts = re.split(r"(?m)^(?=# Session )", text)
    for part in parts:
        if not part.strip():
            continue
        first = part.splitlines()[0] if part.splitlines() else ""
        sid = first.rsplit(" · ", 1)[-1].strip() if " · " in first else "unknown"
        for i in range(0, len(part), chunk_chars):
            piece = part[i : i + chunk_chars].strip()
            if piece:
                out.append(Passage(sid, first, piece, i))
    return out


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.n = len(docs)
        self.tf: list[Counter] = [Counter(d) for d in docs]
        self.dl = [len(d) for d in docs]
        self.avgdl = (sum(self.dl) / self.n) if self.n else 0.0
        df: Counter = Counter()
        for c in self.tf:
            df.update(c.keys())
        self.idf = {w: math.log(1 + (self.n - n + 0.5) / (n + 0.5)) for w, n in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokens(query)
        out = []
        for c, dl in zip(self.tf, self.dl):
            s = 0.0
            for w in q:
                if w not in c:
                    continue
                idf = self.idf.get(w, 0.0)
                f = c[w]
                s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            out.append(s)
        return out

    def top(self, query: str, k: int = 8) -> list[int]:
        sc = self.scores(query)
        ranked = sorted(range(len(sc)), key=lambda i: sc[i], reverse=True)[:k]
        return [i for i in ranked if sc[i] > 0]


class Retriever:
    def __init__(self, corpus_text: str, chunk_chars: int = 2400):
        self.passages = chunk_corpus(corpus_text, chunk_chars)
        self.index = BM25([tokens(p.text) for p in self.passages])

    def search(self, query: str, k: int = 8) -> list[Passage]:
        return [self.passages[i] for i in self.index.top(query, k)]

    def context(self, query: str, k: int = 8) -> str:
        hits = self.search(query, k)
        return "\n\n".join(f"[passage from {p.session_id}, offset {p.start}]\n{p.text}" for p in hits)
