"""매크로 동작 데이터 모델."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ActionType(str, Enum):
    MOUSE_MOVE = "mouse_move"
    MOUSE_CLICK = "mouse_click"
    MOUSE_SCROLL = "mouse_scroll"
    KEY_PRESS = "key_press"
    KEY_RELEASE = "key_release"


@dataclass
class MacroAction:
    """단일 매크로 동작. delay는 이전 동작 이후 대기 시간(초)."""

    action_type: str
    delay: float = 0.0
    x: int | None = None
    y: int | None = None
    button: str | None = None
    pressed: bool | None = None
    dx: int | None = None
    dy: int | None = None
    key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MacroAction:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def display_text(self) -> str:
        t = self.action_type
        if t == ActionType.MOUSE_MOVE.value:
            return f"마우스 이동 → ({self.x}, {self.y})  [{self.delay:.3f}s]"
        if t == ActionType.MOUSE_CLICK.value:
            state = "누름" if self.pressed else "뗌"
            return f"마우스 {self.button} {state}  [{self.delay:.3f}s]"
        if t == ActionType.MOUSE_SCROLL.value:
            return f"마우스 스크롤 ({self.dx}, {self.dy})  [{self.delay:.3f}s]"
        if t in (ActionType.KEY_PRESS.value, ActionType.KEY_RELEASE.value):
            state = "누름" if t == ActionType.KEY_PRESS.value else "뗌"
            return f"키 {self.key} {state}  [{self.delay:.3f}s]"
        return f"{t}  [{self.delay:.3f}s]"


@dataclass
class TriggerBinding:
    """트리거 단축키 (키보드 키 또는 마우스 버튼)."""

    kind: str  # "keyboard" | "mouse"
    key: str | None = None
    button: str | None = None

    def display_text(self) -> str:
        if self.kind == "keyboard" and self.key:
            return f"키보드: {self.key}"
        if self.kind == "mouse" and self.button:
            return f"마우스: {self.button}"
        return "(미설정)"


class ExecutionMode(str, Enum):
    ONCE = "once"
    HOLD = "hold"
    TOGGLE = "toggle"


def actions_to_json(actions: list[MacroAction]) -> str:
    return json.dumps([a.to_dict() for a in actions], ensure_ascii=False, indent=2)


def actions_from_json(text: str) -> list[MacroAction]:
    data = json.loads(text)
    return [MacroAction.from_dict(item) for item in data]
