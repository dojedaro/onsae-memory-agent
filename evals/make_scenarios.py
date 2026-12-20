"""Ask a different model (Opus; Onsae runs on Sonnet) to write test conversations.

It never sees Onsae's code or prompts. Each file is checked by rule before it is accepted.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onsae.llm import ClaudeCLI, parse_json

OUT = Path(__file__).parent / "scenarios" / "b"
# Topics are assigned, because the first set (a) kept reusing the same few: six of eight people
# disliked cucumber. (Person, topics for the recall questions, topics for the absent questions.)
PEOPLE = [
    (
        "a subway train driver, 41, who writes poems",
        "a lost object, a first job, a phobia",
        "a favourite poet, a wedding date, a school nickname",
    ),
    (
        "a piano teacher who moved to Jeju",
        "why they moved, an old injury, a neighbour",
        "a first student, a parent's job, a favourite season",
    ),
    (
        "a university freshman living in a dormitory",
        "a roommate's habit, a scholarship, a hobby they quit",
        "a professor's name, a blood type, a childhood dream",
    ),
    (
        "a night-shift convenience-store worker preparing a webtoon",
        "the webtoon's hero, a regular customer, what they eat after work",
        "a favourite webtoon artist, a sibling's job, a tattoo",
    ),
    (
        "a mother returning to office work after six years",
        "a child's fear, a former boss, a bus route",
        "a wedding venue, a favourite drama, a best friend's name",
    ),
    (
        "an exchange student from a Korean family in Brazil",
        "a grandparent's saying, a language mistake, a sport",
        "a visa problem, a favourite team, a pet",
    ),
    (
        "a beekeeper in Gangwon-do, 52",
        "a storm, a child's career, a favourite tool",
        "a spouse's hometown, a hospital visit, a car model",
    ),
    (
        "a K-pop dance-cover team leader with a day job at a bank",
        "a missed competition, a team member, a lucky item",
        "a salary, a first concert, an ex-partner",
    ),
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

Then write questions the person asks at a final check-in, {tail} days after the last chat. \
Ask them indirectly, the way a person tests a friend, without giving the answer away, and worded \
differently from the history:
- 3 "recall" questions about stable facts from days 1 to 4, on these topics: {recall};
- 2 "update" questions about the changed facts (right answer: the current value);
- 3 "absent" questions about things the person NEVER mentioned but that sound like they might \
have, on these topics: {absent}. Make sure the history says nothing about them.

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
    person, recall, absent = PEOPLE[i]
    prompt = PROMPT.format(
        person=person, recall=recall, absent=absent, casual=CASUAL if i % 2 else "", tail=5 + i
    )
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
