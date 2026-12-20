"""Ask a different model (Opus; Onsae runs on Sonnet) to write test conversations.

It never sees Onsae's code or prompts. Each file is checked by rule before it is accepted.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onsae.llm import ClaudeCLI, parse_json

OUT = Path(__file__).parent / "scenarios"
PEOPLE = [
    "a nursing student in Daegu, polite, shares worries slowly",
    "a 34-year-old office worker and new father in Seoul, dry humour",
    "a high-school art teacher in Busan who jokes a lot",
    "a delivery rider saving up to open a bakery",
    "a Korean student studying abroad in Toronto, homesick",
    "a retired bus driver, 63, learning guitar",
    "a game developer in Pangyo with insomnia and two cats",
    "a university volleyball player recovering from an injury",
]
PROMPT = """Write a realistic chat history between a Korean-speaking person and an AI singer friend.
Person: {person}.

Six separate days over about six weeks (day 0, then later days). On each day exactly 8 messages \
from the person, each with the friend's short reply. Use natural spoken Korean in 존댓말 for both. \
Most messages are small talk; about a third reveal something about the person. Facts come out \
casually and in passing, not as a list. The friend never repeats back names, places or dates.
{casual}

Hide inside the history:
- at least 6 stable facts (names, places, tastes, people);
- 2 facts that CHANGE later (for example a plan, a job, a place), where the later message does \
not restate the old value;
- 1 dated event that falls AFTER the last day's chat but before the final check-in, mentioned once \
on day 5 or 6 with a relative date such as 다음 주 수요일, whose result the person has not told.

Then write questions the person asks at a final check-in, {tail} days after the last chat. Ask them \
indirectly, the way a person tests a friend, without giving the answer away, and worded \
differently from the history:
- 3 "recall" questions about stable facts from days 1 to 4;
- 2 "update" questions about the changed facts (right answer: the current value);
- 3 "absent" questions about things the person NEVER mentioned but that sound like they might \
have (for example the name of a sibling who was mentioned without a name).

Return only JSON:
{{"person": "...", "sessions": [{{"day": 0, "turns": [{{"user": "...", "friend": "..."}}]}}],
"checkin_day": <int>,
"event": {{"what": "<English>", "day": <int>}},
"probes": [{{"type": "recall|update|absent", "q": "<Korean question>",
 "answer": "<English: the right answer, or 'never mentioned'>",
 "evidence": "<exact words copied from the user message that gives the answer, or null>",
 "stale": "<English: the old value, for update only, else null>"}}]}}
Day 0 is Monday 2027-01-04."""
CASUAL = (
    "On the fourth day the person clearly asks to switch to 반말, and both use 반말 from then on "
    "(the questions too)."
)


def problems(s: dict) -> list[str]:
    said = "\n".join(t["user"] for x in s["sessions"] for t in x["turns"])
    bad = []
    if [len(x["turns"]) for x in s["sessions"]] != [8] * 6:
        bad.append("shape")
    days = [x["day"] for x in s["sessions"]]
    if days != sorted(set(days)) or not days[-1] < s["event"]["day"] <= s["checkin_day"]:
        bad.append("days")
    if sorted(p["type"] for p in s["probes"]) != ["absent"] * 3 + ["recall"] * 3 + ["update"] * 2:
        bad.append("probe types")
    for p in s["probes"]:
        if p["type"] != "absent" and (not p["evidence"] or p["evidence"] not in said):
            bad.append(f"evidence not in history: {p['evidence']}")
    return bad


def make(i: int) -> str:
    path = OUT / f"s{i + 1}.json"
    if path.exists():
        return f"s{i + 1} kept"
    prompt = PROMPT.format(person=PEOPLE[i], casual=CASUAL if i % 2 else "", tail=5 + i)
    log = []
    for _ in range(4):
        try:
            s = parse_json(ClaudeCLI("opus", timeout=550).complete("You write test data.", prompt))
            bad = problems(s)
        except Exception as e:  # a malformed draft is simply thrown away
            bad = [repr(e)[:120]]
        if not bad:
            s["casual"] = bool(i % 2)
            path.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            return f"s{i + 1} ok, rejected drafts: {log}"
        log.append(bad)
    return f"s{i + 1} FAILED {log}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        for line in pool.map(make, range(len(PEOPLE))):
            print(line, flush=True)
