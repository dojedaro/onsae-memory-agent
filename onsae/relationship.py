"""Closeness, speech level and mood. The model reports signals; these rules decide what changes."""

from __future__ import annotations

from dataclasses import asdict, dataclass

STAGES = [(0, "stranger"), (25, "getting to know"), (70, "close")]
DAILY_CAP = 18  # nobody becomes a close friend in one evening
MOOD_REST = 0.2


def _clamp(x, low: float, high: float) -> float:
    try:
        return max(low, min(high, float(x)))
    except (TypeError, ValueError):
        return 0.0


@dataclass
class Relationship:
    closeness: float = 0.0
    gained_today: float = 0.0
    casual: bool = False  # 반말 only after the user agrees to it
    asked_casual: bool = False
    mood: float = MOOD_REST  # -1 low … +1 bright
    days_met: int = 1

    @property
    def stage(self) -> str:
        return [name for floor, name in STAGES if self.closeness >= floor][-1]

    @property
    def level(self) -> str:
        return "casual" if self.casual else "formal"

    @property
    def may_ask_casual(self) -> bool:
        return self.stage == "close" and not self.casual and not self.asked_casual

    def observe(self, signals: dict) -> None:
        """One user message. Sharing something personal moves closeness more than small talk."""
        warmth = _clamp(signals.get("warmth"), -1, 1)
        gain = 1 + 4 * _clamp(signals.get("disclosure"), 0, 2) + 2 * warmth
        if gain > 0:
            gain = min(gain, DAILY_CAP - self.gained_today)
            self.gained_today += gain
        self.closeness = _clamp(self.closeness + gain, 0, 100)
        self.mood = _clamp(0.6 * self.mood + 0.4 * _clamp(signals.get("mood"), -1, 1), -1, 1)
        if signals.get("casual") == "invite":
            self.casual = True
        elif signals.get("casual") == "refuse":
            self.casual = False

    def new_day(self, days_passed: int) -> None:
        talked = self.gained_today > 0  # opening the app and leaving is not friendship
        self.gained_today = 0.0
        self.days_met += talked
        # A long silence cools things a little, but not back to strangers.
        cooling = max(0, days_passed - 14) * 0.5
        self.closeness = max(min(self.closeness, 25.0), self.closeness - cooling) + 4 * talked
        self.closeness = min(self.closeness, 100.0)
        self.mood = MOOD_REST + (self.mood - MOOD_REST) * 0.5**days_passed

    def dict(self) -> dict:
        return {**asdict(self), "stage": self.stage, "level": self.level}
