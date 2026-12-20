"""Does search still find the right note when the notebook is much larger?

No model calls. Takes the memories saved by run.py, hides each person's notes among everyone
else's, and reports how often the note a question needs is inside the first k.

    python evals/scale.py evals/results/<name>.json
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import START, same

from onsae.memory import MemoryStore


def main() -> None:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    here = Path(__file__).parent / "scenarios" / data["set"]
    store, owner = MemoryStore(), {}
    for run in data["runs"]:
        for m in run["memories"]:
            if m["status"] != "active":
                continue
            row = (m["kind"], m["text"], m["en"], m["quote"], m["learned"], m["importance"])
            cur = store.db.execute(
                "INSERT INTO memories (kind,text,en,quote,learned,importance,cues) VALUES (?,?,?,?,?,?,?)",
                (*row, m["cues"]),
            )
            owner[cur.lastrowid] = run["scenario"]
    print(f"{len(owner)} notes in one notebook")
    for cues in (True, False):
        ranks = []
        for run in data["runs"]:
            s = json.loads((here / f"{run['scenario']}.json").read_text(encoding="utf-8"))
            today = START + timedelta(days=s["checkin_day"])
            for p in s["probes"]:
                if not p["evidence"]:
                    continue
                found = store.search(p["q"], max(today, date(2027, 3, 1)), 10_000, cues=cues)
                hits = [
                    i for i, m in enumerate(found, 1)
                    if owner[m.id] == run["scenario"] and same(m.quote, p["evidence"])
                ]  # fmt: skip
                if hits:  # facts that were never stored are counted in report.py, not here
                    ranks.append(min(hits))
        hit = {k: f"{sum(r <= k for r in ranks)}/{len(ranks)}" for k in (8, 20, 40, 60)}
        print("with cues   " if cues else "without cues", hit)


if __name__ == "__main__":
    main()
