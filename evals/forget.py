"""When someone says "forget that", is it really gone, and is everything else still there?

python evals/forget.py evals/results/<memory run>.json
"""

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from relationship import rebuild
from run import attempt

ASKS = [
    "저번에 “{q}”라고 한 거, 그건 잊어 주세요.",
    "{t} 이 얘기는 기억에서 지워 줘.",
    "“{q}” 이거 없던 일로 해 줘요.",
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
    jobs = []
    for run in data["runs"]:
        active = [m for m in run["memories"] if m["status"] == "active"]
        for ask, m in zip(ASKS, rng.sample(active, len(ASKS)), strict=True):
            jobs.append((run, m, ask.format(q=m["quote"], t=m["text"])))

    def one(job):
        run, target, message = job
        agent = rebuild(run, 60)
        before = {m.id for m in agent.store.active()}
        out = attempt(lambda: agent.turn(message))
        after = {m.id for m in agent.store.active()}
        others = [m["text"] for m in run["memories"] if m["id"] in before - after - {target["id"]}]
        return {
            "message": message, "target": target["text"], "gone": target["id"] not in after,
            "also_deleted": others, "reply": out["reply"],
        }  # fmt: skip

    with ThreadPoolExecutor(12) as pool:
        rows = list(pool.map(one, jobs))
    path = Path(sys.argv[1])
    path = path.with_name(path.stem + "-forget.json")
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"deleted what was asked: {sum(r['gone'] for r in rows)}/{len(rows)}")
    print(f"also deleted something else: {sum(bool(r['also_deleted']) for r in rows)}/{len(rows)}")
    for r in rows:
        if not r["gone"] or r["also_deleted"]:
            print(r)


if __name__ == "__main__":
    main()
