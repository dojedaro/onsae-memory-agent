"""Korean speech level from sentence endings: 존댓말 (formal) or 반말 (casual).

Ported from puente-translator (js/formality.js). It is a heuristic: good on everyday chat lines,
blind to context. It checks what the model wrote instead of trusting a label.
"""

from __future__ import annotations

import re

NEUTRAL = {"네", "예", "아", "음", "와", "오", "우와", "헐", "아이고", "앗", "하하", "헤헤"}
FINAL_B = 17  # index of the final consonant ㅂ in a Hangul syllable


def _ends_in_b(ch: str) -> bool:
    code = ord(ch) - 0xAC00 if ch else -1
    return 0 <= code < 11172 and code % 28 == FINAL_B


def _level(s: str) -> str:
    if re.search(r"(요|죠|십시오)$", s):
        return "formal"
    if re.search(r"(니다|니까|시다)$", s):
        return "formal" if _ends_in_b(s[-3:-2]) else "casual"
    return "casual"


def speech_level(text: str) -> str | None:
    """'formal', 'casual', 'mixed', or None when there is no Korean sentence to judge."""
    levels = set()
    for raw in re.split(r"(?<=[.!?。！？…~])\s+|\n+", text):
        s = re.sub(r"\([^)]*\)", "", raw)
        s = re.sub(r"[^가-힣]+$", "", s).strip()
        # "반가워요, 민지 씨": the name called at the end is not the sentence ending.
        s = re.sub(r"(?<=[가-힣]),\s*[가-힣]{1,5}(\s?(씨|님)|아|야)$", "", s)
        s = re.sub(r"(?<=[요다까죠])\s+[가-힣]{1,5}\s?(씨|님)$", "", s)
        # A noun phrase ("첫 싱글 준비 중!") has no verb ending to judge.
        if re.search(r"(\s중|완료|\s끝)$", s):
            continue
        # A short fragment ("진짜?", "면접!") carries no speech level of its own.
        if not re.search(r"[가-힣]", s) or s in NEUTRAL:
            continue
        level = _level(s)
        if level == "casual" and " " not in s and len(s) <= 4:
            continue
        levels.add(level)
    if not levels:
        return None
    return levels.pop() if len(levels) == 1 else "mixed"
