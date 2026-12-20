"""Long-term memory: what is stored, what is refused, and what is brought back.

Two rules make it trustworthy:
1. Nothing is stored unless the model can quote the user's own words for it (see `apply`).
2. A changed fact supersedes the old one. The old one stays visible but is never retrieved.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date

KINDS = {"fact", "preference", "event", "feeling", "person"}
# Never stored, whatever the model says: phone numbers, Korean ID numbers, card numbers.
SENSITIVE = re.compile(
    r"(?:\+?82[-\s.]?|0)1\d[-\s.]?\d{3,4}[-\s.]?\d{4}|\d{6}[-\s]?[1-8]\d{6}|(?:\d{4}[-\s]?){3}\d{4}"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, text TEXT NOT NULL, en TEXT NOT NULL DEFAULT '',
  quote TEXT NOT NULL, learned TEXT NOT NULL, event_date TEXT, importance INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'active', replaced_by INTEGER, followed_up INTEGER NOT NULL DEFAULT 0,
  cues TEXT NOT NULL DEFAULT ''
)"""


@dataclass
class Memory:
    id: int
    kind: str
    text: str
    en: str
    quote: str
    learned: str
    event_date: str | None
    importance: int
    status: str
    replaced_by: int | None
    followed_up: int
    cues: str = ""

    def dict(self) -> dict:
        return asdict(self)


def _squash(s: str) -> str:
    return re.sub(r"[\W_]+", "", s).lower()


def _grams(s: str) -> Counter:
    """Character bigrams: they survive Korean particles (콩이는, 콩이가) without a tokenizer."""
    grams: Counter = Counter()
    for word in re.findall(r"[가-힣]+|[a-z0-9]+", s.lower()):
        if re.match(r"[a-z0-9]", word):
            grams[word] += 1
        else:
            grams.update(word[i : i + 2] for i in range(max(1, len(word) - 1)))
    return grams


class MemoryStore:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(SCHEMA)

    # ---- reading

    def all(self) -> list[Memory]:
        return [Memory(*r) for r in self.db.execute("SELECT * FROM memories ORDER BY id")]

    def active(self) -> list[Memory]:
        return [m for m in self.all() if m.status == "active"]

    def due(self, today: date) -> list[Memory]:
        """Events whose day has passed within two weeks and that nobody has asked about yet."""
        out = []
        for m in self.active():
            if m.event_date and not m.followed_up:
                if 0 <= (today - date.fromisoformat(m.event_date)).days <= 14:
                    out.append(m)
        return out

    def search(self, query: str, today: date, k: int = 8, cues: bool = True) -> list[Memory]:
        """Rank by word overlap (rare words count more), then importance and recency.

        Cues are words written when the memory was stored, for the situations where it matters.
        They let "packing a lunch box" find "cannot stand cucumber", which shares no word with it.
        """
        pool = self.active()
        docs = {m.id: _grams(f"{m.text} {m.quote} {m.en} {m.cues if cues else ''}") for m in pool}
        seen_in: Counter = Counter()
        for grams in docs.values():
            seen_in.update(grams.keys())
        wanted = _grams(query)

        def score(m: Memory) -> float:
            overlap = sum(math.log(1 + len(pool) / seen_in[g]) for g in wanted if g in docs[m.id])
            age = (today - date.fromisoformat(m.learned)).days
            return overlap + 0.5 * m.importance + 0.5 * math.exp(-max(age, 0) / 30)

        return sorted(pool, key=lambda m: (-score(m), -m.id))[:k]

    # ---- writing

    def apply(self, ops: list[dict], user_text: str, today: date) -> list[dict]:
        """Apply the model's proposed changes. Every one is checked; the log says what happened."""
        return [self._apply_one(op, user_text, today) for op in ops if isinstance(op, dict)]

    def _apply_one(self, op: dict, user_text: str, today: date) -> dict:
        name, text = op.get("op"), str(op.get("text") or "").strip()
        quote = str(op.get("quote") or "").strip()
        log = {"op": name, "text": text, "en": str(op.get("en") or ""), "quote": quote}

        def refuse(why: str) -> dict:
            return {**log, "accepted": False, "why": why}

        # First, and over every field, so a private number cannot survive in a log or a translation.
        if SENSITIVE.search(" ".join(str(v) for v in op.values())):
            return {**refuse("private number"), "text": "", "quote": "", "en": ""}
        if name not in {"add", "update", "forget"}:
            return refuse("unknown operation")
        # Storing needs proof. Forgetting does not: refusing a deletion is the worse mistake.
        if name != "forget" and (len(_squash(quote)) < 2 or _squash(quote) not in _squash(user_text)):
            return refuse("the user never said this")
        active = {m.id: m for m in self.active()}
        old = active.get(op.get("id")) if isinstance(op.get("id"), int) else None
        if name != "add" and old is None:
            return refuse("no such memory")
        if name == "forget":
            self._delete_with_history(old.id)
            return {**log, "accepted": True, "id": old.id, "text": "", "quote": "", "en": ""}
        if not text:
            return refuse("empty memory")
        if any(_squash(m.text) == _squash(text) for m in active.values()):
            return refuse("already known")

        kind = op.get("kind") if op.get("kind") in KINDS else "fact"
        try:
            event_date = date.fromisoformat(op["event_date"]).isoformat()
        except (KeyError, TypeError, ValueError):
            event_date = None
        importance = op.get("importance")
        importance = importance if importance in (1, 2, 3) else 2
        cues = op.get("cues")
        cues = " ".join(map(str, cues)) if isinstance(cues, list) else str(cues or "")
        cur = self.db.execute(
            "INSERT INTO memories (kind,text,en,quote,learned,event_date,importance,cues)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (kind, text, log["en"], quote, today.isoformat(), event_date, importance, cues),
        )
        if old:
            self.db.execute(
                "UPDATE memories SET status='replaced', replaced_by=? WHERE id=?",
                (cur.lastrowid, old.id),
            )
        self.db.commit()
        return {**log, "accepted": True, "id": cur.lastrowid, "replaced": old.id if old else None}

    def _delete_with_history(self, memory_id: int) -> None:
        """Delete a memory and every earlier version of it."""
        self.db.execute(
            "WITH RECURSIVE chain(id) AS (SELECT ? UNION SELECT m.id FROM memories m"
            " JOIN chain c ON m.replaced_by = c.id) DELETE FROM memories WHERE id IN chain",
            (memory_id,),
        )
        self.db.commit()

    def mark_followed_up(self, ids: list[int]) -> None:
        self.db.executemany("UPDATE memories SET followed_up=1 WHERE id=?", [(i,) for i in ids])
        self.db.commit()
