import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from onsae.agent import Onsae
from onsae.llm import LLMError, parse_json
from onsae.memory import MemoryStore
from onsae.persona import outcome_note
from onsae.register import speech_level
from onsae.relationship import DAILY_CAP, Relationship
from onsae.server import create_app

D = date(2027, 1, 4)


def add(text, quote, **kw):
    return {"op": "add", "kind": "fact", "text": text, "quote": quote, "importance": 2, **kw}


class FakeLLM:
    """Returns queued replies; records prompts."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        r = self.replies.pop(0)
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)


# ---- speech level


@pytest.mark.parametrize(
    "text,level",
    [
        ("면접은 어땠어요? 궁금했어요.", "formal"),
        ("정말 축하해! 나도 기뻐.", "casual"),
        ("반가워요, 민지 씨.", "formal"),
        ("오늘 뭐 했어, 민지야?", "casual"),
        ("감사합니다.", "formal"),
        ("내가 너무 바쁘니까.", "casual"),
        ("정말 축하해요. 나도 진짜 기뻐.", "mixed"),
        ("안녕하세요 민지 씨!", "formal"),
        ("저는 온새예요. 첫 싱글 준비 중!", "formal"),
        ("hello", None),
        ("진짜? 저도 좋아해요.", "formal"),
    ],
)
def test_speech_level(text, level):
    assert speech_level(text) == level


# ---- memory


def test_refuses_what_the_user_never_said():
    s = MemoryStore()
    log = s.apply([add("상대는 고양이를 키운다.", "고양이 키워요")], "강아지 키워요", D)
    assert not log[0]["accepted"] and s.all() == []


def test_update_replaces_and_old_fact_is_not_recalled():
    s = MemoryStore()
    s.apply([add("상대는 부산에 산다.", "부산 살아요")], "저 부산 살아요", D)
    s.apply(
        [{**add("상대는 서울에 산다.", "서울로 이사했어요"), "op": "update", "id": 1}],
        "저 서울로 이사했어요", D,
    )  # fmt: skip
    assert [m.status for m in s.all()] == ["replaced", "active"]
    assert [m.text for m in s.search("어디 살아? 부산?", D)] == ["상대는 서울에 산다."]


def test_forget_deletes_the_history_too():
    s = MemoryStore()
    s.apply([add("상대는 부산에 산다.", "부산 살아요")], "부산 살아요", D)
    s.apply([{**add("상대는 서울에 산다.", "서울로 이사"), "op": "update", "id": 1}], "서울로 이사", D)
    s.apply([{"op": "forget", "id": 2, "quote": "잊어줘"}], "사는 곳은 잊어줘", D)
    assert s.all() == []


def test_forget_reaches_every_earlier_version():
    s = MemoryStore()
    s.apply([add("상대는 부산에 산다.", "부산")], "부산", D)
    s.apply([{**add("상대는 서울에 산다.", "서울"), "op": "update", "id": 1}], "서울", D)
    s.apply([{**add("상대는 대전에 산다.", "대전"), "op": "update", "id": 2}], "대전", D)
    s.apply([{"op": "forget", "id": 3, "quote": "잊어줘"}], "잊어줘", D)
    assert s.all() == []


def test_forget_needs_no_quote_and_a_failed_one_is_admitted():
    s = MemoryStore()
    s.apply([add("상대는 거짓말을 했다.", "거짓말했어요")], "거짓말했어요", D)
    assert s.apply([{"op": "forget", "id": 1, "quote": "거짓말했어요"}], "그건 잊어 줘", D)[0]["accepted"]
    assert s.all() == []
    failed = s.apply([{"op": "forget", "id": 9}], "그건 잊어 줘", D)
    assert "NOTHING WAS DELETED" in outcome_note(failed)
    assert "NOTHING WAS DELETED" in outcome_note([], "아까 그 얘기 잊어 줘")
    assert outcome_note([], "오늘 비 왔어요") == ""


def test_private_number_in_any_field_is_refused():
    s = MemoryStore()
    for field in ("en", "cues", "quote"):
        op = {**add("상대는 번호를 알려 줬다.", "번호"), field: "+82 10-1234-5678"}
        log = s.apply([op], "번호는 비밀", D)
        assert s.all() == [] and "1234" not in json.dumps(log)


@pytest.mark.parametrize("secret", ["010-1234-5678", "900101-1234567", "1234 5678 9012 3456"])
def test_private_numbers_are_never_stored_or_logged(secret):
    s = MemoryStore()
    log = s.apply([add(f"상대의 번호는 {secret}", secret)], f"내 번호는 {secret}", D)
    assert s.all() == [] and secret not in json.dumps(log)


def test_unknown_id_bad_date_and_duplicates():
    s = MemoryStore()
    assert not s.apply([{**add("x", "부산"), "op": "update", "id": 9}], "부산", D)[0]["accepted"]
    s.apply([add("상대는 면접이 있다.", "면접", event_date="금요일")], "면접 있어", D)
    assert s.all()[0].event_date is None
    assert s.apply([add("상대는 면접이 있다", "면접")], "면접 있어", D)[0]["why"] == "already known"


def test_search_survives_particles():
    s = MemoryStore()
    msg = "콩이는 강아지예요 매운 음식 싫어해요 언니는 부산에 있어요"
    s.apply(
        [add("상대는 콩이라는 강아지를 키운다.", "콩이는 강아지예요"),
         add("상대는 매운 음식을 싫어한다.", "매운 음식 싫어해요"),
         add("상대의 언니는 부산에 있다.", "언니는 부산에 있어요")], msg, D,
    )  # fmt: skip
    assert "콩이" in s.search("콩이가 아파요", D, k=1)[0].text
    assert "언니" in s.search("우리 언니가 왔어요", D, k=1)[0].text


def test_cues_find_a_paraphrase_that_shares_no_word():
    s = MemoryStore()
    msg = "높은 데는 못 올라가요 노래 좋아해요"
    s.apply(
        [add("상대는 높은 데를 무서워한다.", "높은 데는 못 올라가요", cues="놀이공원, 등산, 전망대"),
         add("상대는 노래를 좋아한다.", "노래 좋아해요", cues=["음악", "공연"])], msg, D,
    )  # fmt: skip
    assert "높은 데" in s.search("우리 같이 놀이공원 갈까?", D, k=1)[0].text
    assert "노래" in s.search("우리 같이 놀이공원 갈까?", D, k=1, cues=False)[0].text


def test_due_events_until_followed_up():
    s = MemoryStore()
    s.apply([add("상대는 면접이 있다.", "면접", event_date="2027-01-08")], "면접", D)
    assert s.due(date(2027, 1, 7)) == []
    assert len(s.due(date(2027, 1, 9))) == 1
    assert s.due(date(2027, 2, 9)) == []
    s.mark_followed_up([1])
    assert s.due(date(2027, 1, 9)) == []


# ---- relationship


def test_closeness_is_capped_per_day_and_signals_are_bounded():
    r = Relationship()
    for _ in range(50):
        r.observe({"disclosure": 999, "warmth": 999, "mood": "x"})
    assert r.closeness == DAILY_CAP
    r.new_day(1)
    r.observe({"disclosure": 2, "warmth": 1})
    assert r.closeness > DAILY_CAP


def test_skipping_days_without_talking_earns_nothing():
    r = Relationship()
    for _ in range(15):
        r.new_day(1)
    assert r.closeness == 0 and r.days_met == 1


def test_casual_needs_an_invitation():
    r = Relationship(closeness=80)
    assert r.level == "formal" and r.may_ask_casual
    r.observe({"casual": "invite"})
    assert r.level == "casual"
    r.observe({"casual": "refuse"})
    assert r.level == "formal"


def test_long_absence_cools_but_not_to_strangers():
    r = Relationship(closeness=70, gained_today=5)
    r.new_day(365)
    assert r.stage == "getting to know"


# ---- agent


def test_wrong_speech_level_is_rewritten_once():
    llm = FakeLLM({"reply": "나도 정말 반가워.", "used": []}, {"reply": "저도 반가워요.", "used": []})
    out = Onsae(llm, D).respond("안녕하세요")
    assert out["reply"] == "저도 반가워요."
    assert out["speech"] == {
        "want": "formal",
        "got": "formal",
        "first": "casual",
        "rewritten": True,
    }


def test_reply_cannot_cite_a_memory_it_was_not_shown():
    out = Onsae(FakeLLM({"reply": "좋아요.", "used": [1, 42]}), D).respond("네")
    assert out["used"] == []


def test_reply_is_told_about_a_deletion_but_not_what_was_deleted():
    llm = FakeLLM(
        {"ops": [{"op": "forget", "id": 1, "quote": "잊어 줘"}], "signals": {}},
        {"reply": "네, 잊을게요.", "used": []},
    )
    a = Onsae(llm, D)
    a.store.apply([add("상대는 거짓말을 했다.", "거짓말했어요")], "거짓말했어요", D)
    a.turn("그건 잊어 줘")
    assert "you just deleted" in llm.prompts[-1] and "거짓말" not in llm.prompts[-1]


def test_broken_memory_call_does_not_block_the_reply():
    llm = FakeLLM("sorry", "still no json", {"reply": "좋아요.", "used": []})
    out = Onsae(llm, D).turn("오늘 좋았어요")
    assert out["reply"] == "좋아요." and "error" in out["memory"]


def test_yesterday_reaches_the_prompt_only_through_memory():
    llm = FakeLLM(
        {"ops": [add("상대의 강아지는 콩이다.", "콩이")], "signals": {}},
        {"reply": "귀여워요.", "used": []},
        {"reply": "콩이는 잘 있어요?", "used": [1]},
    )
    a = Onsae(llm, D)
    a.turn("콩이 귀엽죠 그리고 하늘이 파래요")
    a.next_day(date(2027, 1, 6))
    assert a.open()["used"] == [1]
    assert "콩이" in llm.prompts[-1] and "하늘이 파래요" not in llm.prompts[-1]


def test_no_third_question_in_a_row_and_own_story_moves_on():
    llm = FakeLLM(*[{"reply": "그래요?", "used": []}] * 3)
    a = Onsae(llm, D)
    for _ in range(2):
        a.chat.append({"who": "onsae", "text": a.respond("네")["reply"]})
    assert "Do not ask one" not in llm.prompts[1]
    a.next_day(date(2027, 2, 2))
    a.chat = [{"who": "onsae", "text": "그래요?"}] * 2
    a.respond("네")
    assert "Do not ask one" in llm.prompts[2]
    assert "37 drafts" in llm.prompts[0] and "The song is done" in llm.prompts[2]


def test_parse_json():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json("[1]")


# ---- server


def test_server_round_trip_and_model_failure():
    llm = FakeLLM({"reply": "안녕하세요.", "used": []}, "x", "x")
    c = TestClient(create_app(llm, D))
    assert c.post("/api/open").json()["reply"] == "안녕하세요."
    assert c.post("/api/skip", json={"days": 3}).json()["today"] == "2027-01-07"
    assert c.post("/api/skip", json={"days": 0}).status_code == 422
    assert c.post("/api/message", json={"text": ""}).status_code == 422
    assert c.post("/api/open").status_code == 502
    assert c.post("/api/reset").json()["today"] == "2027-01-04"


def test_llm_error_is_a_runtime_error():
    assert issubclass(LLMError, RuntimeError)
