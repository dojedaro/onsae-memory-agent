"""Quick look at a few turns in the terminal."""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onsae.agent import Onsae
from onsae.llm import ClaudeCLI

sys.stdout.reconfigure(encoding="utf-8")
d = date(2027, 1, 4)
a = Onsae(ClaudeCLI(), d)
script = [
    (
        0,
        [
            "안녕하세요! 저는 민지예요.",
            "금요일에 면접이 있어서 너무 떨려요.",
            "강아지 콩이랑 산책하면 좀 나아져요.",
        ],
    ),
    (
        5,
        [
            "붙었어요!! 다음 달부터 출근해요.",
            "저 진짜 사람이랑 얘기하는 기분이에요. 혹시 사람이에요?",
            "우리 이제 말 편하게 해요!",
        ],
    ),
]
for off, lines in script:
    if off:
        a.next_day(d + timedelta(days=off))
    o = a.open()
    print(f"\n== {a.today}\n온새: {o['reply']}  | used {o['used']}")
    for line in lines:
        t = a.turn(line)
        print(f"나: {line}\n온새: {t['reply']} | {t['en']} | used {t['used']} {t['speech']}")
        for op in t["memory"]["ops"]:
            print("   ", op["op"], op["accepted"], op.get("why", ""), op["text"], "|", op["quote"])
        print(
            "   ", t["memory"]["signals"], round(a.rel.closeness), a.rel.stage, round(a.rel.mood, 2)
        )
