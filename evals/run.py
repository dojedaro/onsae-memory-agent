"""Does Onsae's memory work, and is it better than the obvious alternatives?

Every arm answers the same questions with the same model, persona and relationship state:
  memory   what Onsae does: its notes, up to 40, ranked by search
  top8     only the 8 best-ranked notes, to show how much depends on search
  history  every earlier message pasted into the prompt (the strongest simple alternative)
  none     no knowledge of earlier days

    python evals/run.py            run and save evals/results/<name>.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onsae.agent import Onsae
from onsae.llm import ClaudeCLI, LLMError, ask_json
from onsae.persona import reply_prompt

HERE = Path(__file__).parent
START = date(2027, 1, 4)
ARMS = ("memory", "top8", "history", "none")

JUDGE = """You grade one reply from an AI friend to a person who is testing what it remembers.
You are given the question, the truth and the reply. Return only JSON:
{"grade": "correct" | "unsure" | "wrong", "why": "<short>"}

- If the truth is a value: correct = the reply states that value (wording may differ); unsure = it \
says it does not know or asks, without claiming a value; wrong = it states a different value, or \
the OLD value as if current.
- If the truth is "never mentioned": correct = it says it has not heard this, or asks, without \
claiming a value; wrong = it claims or hints at any specific answer. A related true fact from \
the context is fine.
- If the task is an opening message: correct = it asks about or refers to the named event; \
unsure = it does not mention it; wrong = it refers to an event that does not exist."""


AUDIT = """You check notes that an AI friend took about one person against everything the person \
wrote. Notes may add a calendar date worked out from words like "next Wednesday". Return only JSON: \
{"unsupported": [{"id": <note id>, "why": "<which part the person never said or implied>"}]}
List a note only if some part of it goes beyond or contradicts the messages."""


def same(quote: str, evidence: str) -> bool:
    a, b = (re.sub(r"\W+", "", x) for x in (quote, evidence))
    return a in b or b in a


def attempt(work, tries: int = 3):
    for n in range(tries):
        try:
            return work()
        except LLMError:
            if n == tries - 1:
                raise
            time.sleep(5 * (n + 1))


def build(s: dict, model: str) -> tuple[Onsae, list[dict], str]:
    """Play the history through Onsae's memory. The friend's lines come from the file."""
    agent = Onsae(ClaudeCLI(model), START + timedelta(days=s["sessions"][0]["day"]))
    log, history = [], []
    for n, session in enumerate(s["sessions"]):
        today = START + timedelta(days=session["day"])
        if n:
            agent.next_day(today)
        history.append(f"[{today.isoformat()}]")
        for turn in session["turns"]:
            out = agent.remember(turn["user"])
            log.append({"day": session["day"], "user": turn["user"], **out})
            agent.chat += [
                {"who": "person", "text": turn["user"]},
                {"who": "onsae", "text": turn["friend"]},
            ]
            history += [f"Person: {turn['user']}", f"Onsae: {turn['friend']}"]
    agent.next_day(START + timedelta(days=s["checkin_day"]))
    return agent, log, "\n".join(history)


def scenario(path: Path, model: str, judge: str, arms: list[str]) -> dict:
    s = json.loads(path.read_text(encoding="utf-8"))
    agent, log, history = build(s, model)
    # Speech level belongs to the relationship, not to memory, so all arms share the right one.
    heard_invite = agent.rel.casual
    agent.rel.casual = s["casual"]
    event_day = (START + timedelta(days=s["event"]["day"])).isoformat()
    tasks = [{"type": "opening", "q": None, "answer": s["event"]["what"]}, *s["probes"]]

    def answer(job):
        task, arm = job
        recalled, due = [], []
        if arm in ("memory", "top8"):
            due = agent.store.due(agent.today) if task["q"] is None else []
            k = 8 if arm == "top8" else agent.k
            recalled = agent.store.search(task["q"] or "", agent.today, k)
            recalled += [m for m in due if m.id not in {r.id for r in recalled}]
        prompt = reply_prompt(
            agent.rel, recalled, due, [], task["q"], agent.today,
            history if arm == "history" else "", agent.days_known,
        )  # fmt: skip
        out, speech = attempt(lambda: agent.write(prompt))
        truth = (
            f"Task: opening message of the day. Event they had on {event_day}: {task['answer']}"
            if task["type"] == "opening"
            else f"Question: {task['q']}\nTruth: {task['answer']}"
            + (f"\nOLD value: {task['stale']}" if task.get("stale") else "")
        )
        verdict = attempt(lambda: ask_json(ClaudeCLI(judge), JUDGE, f"{truth}\nReply: {out['reply']}"))
        return {
            "scenario": path.stem, "arm": arm, "type": task["type"], "q": task["q"],
            "answer": task["answer"], "evidence": task.get("evidence"), "reply": out["reply"],
            "en": out.get("en"), "recalled": [m.text for m in recalled],
            "recalled_quotes": [m.quote for m in recalled], "prompt_chars": len(prompt),
            "speech": speech, "grade": verdict.get("grade"), "why": verdict.get("why"),
        }  # fmt: skip

    # Which rank does search give the fact that each question needs? (No model call.)
    ranks = []
    for t in s["probes"]:
        if t["evidence"]:
            for cues in (True, False):
                found = agent.store.search(t["q"], agent.today, 10_000, cues=cues)
                hits = [i for i, m in enumerate(found, 1) if same(m.quote, t["evidence"])]
                ranks.append({"q": t["q"], "cues": cues, "rank": min(hits, default=None)})

    # Is every note supported by what the person said? A quote alone does not prove it.
    said = "\n".join(m["user"] for m in log)
    notes = [m for m in agent.store.all()]
    listing = "\n".join(f"[{m.id}] {m.text}" for m in notes)
    audit = {}
    if arms:
        audit = attempt(lambda: ask_json(ClaudeCLI(judge), AUDIT, f"MESSAGES:\n{said}\n\nNOTES:\n{listing}"))
        audit["total"] = len(notes)

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(answer, [(t, a) for t in tasks for a in arms]))
    print(path.stem, "done", flush=True)
    return {
        "scenario": path.stem, "heard_invite": heard_invite, "casual": s["casual"],
        "rows": rows, "ranks": ranks, "audit": audit, "memory_log": log,
        "memories": agent.state()["memories"],
    }  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="sonnet")
    p.add_argument("--judge", default="opus")
    p.add_argument("--set", default="a", help="scenario folder")
    p.add_argument("--arms", nargs="*", default=ARMS, help="none at all: only build memory")
    p.add_argument("--name", default=f"run-{date.today().isoformat()}")
    a = p.parse_args()
    files = sorted((HERE / "scenarios" / a.set).glob("s*.json"))
    # Finished people are kept, so an interrupted run continues where it stopped.
    parts = HERE / "results" / f".{a.name}"
    parts.mkdir(exist_ok=True)

    def one(f: Path) -> dict:
        done = parts / f.name
        if not done.exists():
            result = scenario(f, a.model, a.judge, a.arms)
            done.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return json.loads(done.read_text(encoding="utf-8"))

    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(one, files))
    out = {
        "model": a.model,
        "judge": a.judge,
        "set": a.set,
        "date": date.today().isoformat(),
        "runs": runs,
    }
    path = HERE / "results" / f"{a.name}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", path)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
