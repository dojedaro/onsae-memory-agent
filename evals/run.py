"""Does Onsae's memory work, and is it better than the obvious alternatives?

Three arms answer the same questions with the same model, persona and relationship state:
  memory   the 8 retrieved memories (plus events that are due)
  none     no knowledge of earlier days
  history  every earlier message pasted into the prompt (the strongest simple alternative)

    python evals/run.py            run and save evals/results/<name>.json
"""

from __future__ import annotations

import argparse
import json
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
ARMS = ("memory", "none", "history")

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


def scenario(path: Path, model: str, judge: str) -> dict:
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
        if arm == "memory":
            due = agent.store.due(agent.today)
            recalled = agent.store.search(task["q"] or "", agent.today, agent.k)
            recalled += [m for m in due if m.id not in {r.id for r in recalled}]
        prompt = reply_prompt(
            agent.rel, recalled, due, [], task["q"], agent.today,
            history if arm == "history" else "",
        )  # fmt: skip
        out, speech = attempt(lambda: agent.write(prompt))
        truth = (
            f"Task: opening message of the day. Event the person had on {event_day}: {task['answer']}"
            if task["type"] == "opening"
            else f"Question: {task['q']}\nTruth: {task['answer']}"
            + (f"\nOLD value: {task['stale']}" if task.get("stale") else "")
        )
        verdict = attempt(
            lambda: ask_json(ClaudeCLI(judge), JUDGE, f"{truth}\nReply: {out['reply']}")
        )
        return {
            "scenario": path.stem, "arm": arm, "type": task["type"], "q": task["q"],
            "answer": task["answer"], "evidence": task.get("evidence"), "reply": out["reply"],
            "en": out.get("en"), "recalled": [m.text for m in recalled],
            "recalled_quotes": [m.quote for m in recalled], "prompt_chars": len(prompt),
            "speech": speech, "grade": verdict.get("grade"), "why": verdict.get("why"),
        }  # fmt: skip

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(answer, [(t, a) for t in tasks for a in ARMS]))
    print(path.stem, "done", flush=True)
    return {
        "scenario": path.stem, "heard_invite": heard_invite, "casual": s["casual"],
        "rows": rows, "memory_log": log, "memories": agent.state()["memories"],
    }  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="sonnet")
    p.add_argument("--judge", default="opus")
    p.add_argument("--name", default=f"run-{date.today().isoformat()}")
    a = p.parse_args()
    files = sorted((HERE / "scenarios").glob("s*.json"))
    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(lambda f: scenario(f, a.model, a.judge), files))
    out = {"model": a.model, "judge": a.judge, "date": date.today().isoformat(), "runs": runs}
    path = HERE / "results" / f"{a.name}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", path)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
