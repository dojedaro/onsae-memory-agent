"""The loop: remember what was just said, recall what matters, reply, check the reply."""

from __future__ import annotations

from datetime import date

from .llm import LLM, LLMError, ask_json
from .memory import MemoryStore
from .persona import MEMORY_SYSTEM, REPLY_SYSTEM, memory_prompt, outcome_note, reply_prompt
from .register import speech_level
from .relationship import Relationship

KOREAN_NAME = {"formal": "존댓말 (해요체)", "casual": "반말 (해체)"}


class Onsae:
    def __init__(self, llm: LLM, today: date, store: MemoryStore | None = None, k: int = 40):
        self.llm, self.today, self.k = llm, today, k
        self.first_day = today
        self.store = store or MemoryStore()
        self.rel = Relationship()
        self.chat: list[dict] = []  # today's conversation only; older days live in memory

    @property
    def days_known(self) -> int:
        return (self.today - self.first_day).days + 1

    def next_day(self, today: date) -> None:
        if today <= self.today:
            raise ValueError("time only moves forward")
        self.rel.new_day((today - self.today).days)
        self.today, self.chat = today, []

    def remember(self, message: str) -> dict:
        """Update memory and relationship from one message. Failing here never blocks the reply."""
        known = self.store.search(message, self.today, k=60)
        try:
            prompt = memory_prompt(known, self.chat, message, self.today)
            out = ask_json(self.llm, MEMORY_SYSTEM, prompt)
        except LLMError as e:
            return {"ops": [], "signals": {}, "error": str(e)}
        ops = out.get("ops") if isinstance(out.get("ops"), list) else []
        signals = out.get("signals") if isinstance(out.get("signals"), dict) else {}
        self.rel.observe(signals)
        return {"ops": self.store.apply(ops, message, self.today), "signals": signals}

    def respond(self, message: str | None, done: list[dict] | None = None) -> dict:
        """Write one message. `None` means the person just opened the chat.

        `done` is what memory just did, so the reply can confirm a deletion or a refusal truthfully.
        """
        query = message or " ".join(c["text"] for c in self.chat[-2:])
        # Asked about when the chat opens, so an old event never hijacks the answer to a question.
        due = self.store.due(self.today) if message is None else []
        recalled = self.store.search(query, self.today, self.k)
        recalled += [m for m in due if m.id not in {r.id for r in recalled}]
        prompt = reply_prompt(
            self.rel, recalled, due, self.chat, message, self.today, days_known=self.days_known
        )
        prompt += outcome_note(done or [], message or "")
        asked = self.rel.may_ask_casual
        out, check = self.write(prompt)
        shown = {m.id for m in recalled}
        used = [i for i in out.get("used") or [] if i in shown]
        self.store.mark_followed_up([m.id for m in due if m.id in used])
        if asked and any(w in out["reply"] for w in ("반말", "말 놓", "말 편하게")):
            self.rel.asked_casual = True
        return {
            "reply": out["reply"], "en": str(out.get("en") or ""), "used": used,
            "recalled": sorted(shown), "speech": check,
        }  # fmt: skip

    def write(self, prompt: str) -> tuple[dict, dict]:
        """Get a reply, check its speech level by rule, and allow one rewrite."""
        want = self.rel.level
        first = None
        for attempt in (1, 2):
            out = ask_json(self.llm, REPLY_SYSTEM, prompt)
            if not isinstance(out.get("reply"), str) or not out["reply"].strip():
                raise LLMError("empty reply")
            got = speech_level(out["reply"])
            first = first or got or "none"
            if got in (want, None) or attempt == 2:
                return out, {"want": want, "got": got, "first": first, "rewritten": attempt == 2}
            prompt += (
                f"\n\nYour draft was: {out['reply']}\nIt was not entirely in {KOREAN_NAME[want]}."
                " Rewrite it so every sentence is."
            )
        raise AssertionError("unreachable")

    def open(self) -> dict:
        out = self.respond(None)
        self.chat.append({"who": "onsae", "text": out["reply"]})
        return {**out, "memory": {"ops": [], "signals": {}}, "state": self.state()}

    def turn(self, message: str) -> dict:
        memory = self.remember(message)
        out = self.respond(message, memory["ops"])
        self.chat += [{"who": "person", "text": message}, {"who": "onsae", "text": out["reply"]}]
        return {**out, "memory": memory, "state": self.state()}

    def state(self) -> dict:
        return {
            "today": self.today.isoformat(),
            "relationship": self.rel.dict(),
            "memories": [m.dict() for m in self.store.all()],
        }
