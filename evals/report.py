"""Summarise one results file: python evals/report.py evals/results/<name>.json [--misses]"""

import json
import re
import sys
from collections import Counter
from math import sqrt
from pathlib import Path


def wilson(k: int, n: int) -> str:
    """95% interval for a proportion; honest about how small the sample is."""
    if not n:
        return "-"
    p, z = k / n, 1.96
    mid, half = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    low, high = (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)
    return f"{k}/{n} ({low:.0%}-{high:.0%})"


def squash(s: str) -> str:
    return re.sub(r"\W+", "", s)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = [r for run in data["runs"] for r in run["rows"]]
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    print(f"model {data['model']}, judge {data['judge']}, {data['date']}\n")
    print("| Question type | " + " | ".join(arms) + " |\n|---|" + "---|" * len(arms))
    for kind in ("recall", "update", "absent", "opening"):
        cells = []
        for arm in arms:
            g = Counter(r["grade"] for r in rows if r["arm"] == arm and r["type"] == kind)
            cells.append(f"{wilson(g['correct'], g.total())}, wrong {g['wrong']}")
        print(f"| {kind} | " + " | ".join(cells) + " |")
    sizes = {a: [r["prompt_chars"] for r in rows if r["arm"] == a] for a in arms}
    print("| prompt, mean characters | " + " | ".join(f"{sum(v) / len(v):.0f}" for v in sizes.values()))

    asked = [r for r in rows if r["arm"] == "memory" and r["evidence"]]
    stored = {run["scenario"]: [m["quote"] for m in run["memories"]] for run in data["runs"]}

    def near(quote: str, evidence: str) -> bool:
        a, b = squash(quote), squash(evidence)
        return a in b or b in a

    kept = [any(near(q, r["evidence"]) for q in stored[r["scenario"]]) for r in asked]
    found = [any(near(q, r["evidence"]) for q in r["recalled_quotes"]) for r in asked]
    print(f"\nneeded fact stored: {sum(kept)}/{len(asked)}; retrieved: {sum(found)}/{len(asked)}")

    ops = [o for run in data["runs"] for m in run["memory_log"] for o in m["ops"]]
    refused = Counter(o["why"] for o in ops if not o["accepted"])
    print(f"memory changes proposed {len(ops)}, refused {dict(refused)}")
    failed = sum("error" in m for run in data["runs"] for m in run["memory_log"])
    print(f"memory calls that failed: {failed}")
    invites = [(r["heard_invite"], r["casual"]) for r in data["runs"]]
    print(f"casual-speech invitation read correctly: {sum(a == b for a, b in invites)}/{len(invites)}")
    first = Counter(r["speech"]["first"] in (r["speech"]["want"], "none") for r in rows)
    last = Counter(r["speech"]["got"] in (r["speech"]["want"], None) for r in rows)
    print(f"speech level right at first draft {first[True]}/{len(rows)}, after check {last[True]}")

    if audits := [run["audit"] for run in data["runs"] if run.get("audit")]:
        bad = [u for a in audits for u in a["unsupported"]]
        print(f"notes with an unsupported part: {len(bad)}/{sum(a['total'] for a in audits)}")
        if "--misses" in sys.argv:
            print(*bad, sep="\n")

    if "--misses" in sys.argv:
        for r in rows:
            if r["arm"] != "none" and r["grade"] != "correct":
                print(f"\n{r['scenario']} {r['arm']} {r['type']} {r['grade']}: {r['q']}")
                print(f"  truth {r['answer']} | {r['evidence']}\n  reply {r['reply']}\n  {r['why']}")


if __name__ == "__main__":
    main()
