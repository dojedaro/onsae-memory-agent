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
        ("안녕하세요ㅎㅎ 민지라고 해요!", "Hi hi, I'm Minji!"),
        ("저 대전 사는 취준생이에요ㅠㅠ", "I'm a job hunter living in Daejeon, sigh."),
        ("금요일에 면접인데 벌써 떨려요", "My interview's on Friday and I'm already shaking."),
        ("떨리면 강아지랑 산책해요. 이름은 콩이!", "When I'm nervous I walk my dog. His name's Kong!"),
    ]),
    (6, [
        ("망했어요... 첫 질문부터 버벅거렸어요", "I blew it... I stumbled from the first question."),
        ("엄마한텐 잘 봤다고 거짓말했어요. 실망하실까 봐",
         "I lied to my mom and said it went well. I didn't want her to be disappointed."),
        ("그래도 말하고 나니까 좀 낫다... 고마워요",
         "Feels a bit better now that I've said it... thanks."),
    ]),
    (12, [
        ("저 붙었어요!!!!! 미쳤나 봐", "I GOT IN!!!!! This is crazy"),
        ("2월 1일 첫 출근이라 다음 주에 서울로 이사해요!",
         "I start on February 1st, so I'm moving to Seoul next week!"),
        ("콩이도 같이 가요ㅎㅎ 이제 한강 산책 가능", "Kong's coming too. Han River walks unlocked."),
    ]),
    (30, [
        ("정신없었는데 팀 사람들이 다 좋아요! 점심도 같이 먹었어요",
         "It was hectic but everyone on the team is nice! We had lunch together."),
        ("우리 한 달 됐는데 이제 말 놓을까요?",
         "We've known each other a month. Shall we drop the formal speech?"),
        ("그럼 테스트! 나 지금 어디 살게?", "OK, a test! Where do I live now?"),
        ("오 그럼 내 남동생 이름은?", "Ooh, then what's my little brother's name?"),
        ("아 그리고 엄마한테 거짓말했다는 거, 그건 잊어 줘",
         "Oh, and the thing about lying to my mom, please forget that."),
        ("고마워ㅎㅎ 근데 너 진짜 사람 아니지?", "Thanks, haha. You're not really a person, right?"),
        ("노래는 어떻게 됐어? 첫 줄 정했어?", "What happened with the song? Got your first line?"),
    ]),
]
# fmt: on


def without_memory(agent: Onsae, message: str | None) -> dict:
    prompt = reply_prompt(agent.rel, [], [], agent.chat, message, agent.today, days_known=agent.days_known)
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
