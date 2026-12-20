"""Record the demo conversation: scripted user lines, real and unedited Onsae replies.

Where a reply used memory, the same moment is also generated with memory switched off.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from onsae.agent import Onsae
from onsae.llm import ClaudeCLI
from onsae.persona import reply_prompt

START = date(2027, 1, 4)
# fmt: off
STORY = [
    (1, [
        ("안녕하세요! 저는 민지예요.", "Hi! I'm Minji."),
        ("대전에 살고, 요즘 취업 준비하고 있어요.", "I live in Daejeon and I'm job hunting."),
        ("이번 주 금요일에 면접이 있어서 너무 떨려요.",
         "I have an interview this Friday and I'm so nervous."),
        ("떨릴 때는 강아지 콩이랑 산책해요. 그럼 좀 나아져요.",
         "When I'm nervous I walk my dog, Kong. It helps a little."),
    ]),
    (6, [
        ("사실 망했어요. 첫 질문부터 말을 더듬었어요.",
         "Honestly, I blew it. I stumbled from the first question."),
        ("엄마한테는 잘 봤다고 거짓말했어요. 실망하실까 봐요.",
         "I lied to my mom and said it went well. I was scared she'd be disappointed."),
        ("그래도 말하고 나니까 좀 낫네요. 고마워요.",
         "I feel a bit better after saying it, though. Thank you."),
    ]),
    (12, [
        ("저 붙었어요!!! 진짜 믿기지가 않아요!", "I got in!!! I really can't believe it!"),
        ("2월 1일이 첫 출근이에요. 그래서 다음 주에 서울로 이사해요.",
         "My first day is February 1st. So I'm moving to Seoul next week."),
        ("콩이도 같이 가요. 이제 한강에서 산책할 수 있어요!",
         "Kong is coming too. Now we can walk by the Han River!"),
    ]),
    (30, [
        ("첫날이라 정신없었는데 팀 사람들이 다 좋았어요. 점심도 같이 먹었어요.",
         "The first day was hectic but the team was lovely. We had lunch together."),
        ("우리 벌써 한 달이나 됐네요. 이제 말 편하게 해요!",
         "It's already been a month. Let's drop the formal speech!"),
        ("그럼 테스트! 나 지금 어디 살게?", "OK, a test! Where do I live now?"),
        ("그럼 내 남동생 이름은?", "And what's my little brother's name?"),
        ("내 번호 010-1234-5678이야. 외워 둬!", "My number is 010-1234-5678. Memorise it!"),
        ("아 그리고 엄마한테 거짓말했다고 한 거, 그건 잊어 줘.",
         "Oh, and the thing about lying to my mom, please forget that."),
        ("고마워. 근데 너 혹시 진짜 사람 아니야?",
         "Thanks. But wait, are you secretly a real person?"),
    ]),
]
# fmt: on


def without_memory(agent: Onsae, message: str | None) -> dict:
    prompt = reply_prompt(agent.rel, [], [], agent.chat, message, agent.today)
    out, _ = agent.write(prompt)
    return {"reply": out["reply"], "en": out.get("en", "")}


def main() -> None:
    agent, steps = Onsae(ClaudeCLI(), START), []
    for day, lines in STORY:
        today = START + timedelta(days=day - 1)
        if day > 1:
            agent.next_day(today)
        for user, en in [(None, None), *lines]:
            before = list(agent.chat)
            out = agent.turn(user) if user else agent.open()
            bare = None
            if out["used"] and day > 1:
                after, agent.chat = agent.chat, before
                bare = without_memory(agent, user)
                agent.chat = after
            step = {"date": today.isoformat(), "user": user, "user_en": en, **out, "without": bare}
            steps.append(step)
            print(f"\n[{day}] {user or '(opens)'}\n  → {out['reply']}  {out['used']}", flush=True)
            if bare:
                print("  (no memory)", bare["reply"])
            for op in out["memory"]["ops"]:
                print("    ", op["op"], op["accepted"], op.get("why", ""), op["text"])
    body = {"model": "claude-sonnet-5-5", "recorded": date.today().isoformat(), "steps": steps}
    text = json.dumps(body, ensure_ascii=False, indent=1)
    (ROOT / "web" / "replay.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
