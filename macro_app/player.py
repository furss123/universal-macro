"""기록된 매크로를 지연 시간과 함께 재현."""

from __future__ import annotations

import threading
import time
from typing import Callable

from pynput import keyboard, mouse
from pynput.keyboard import Key, KeyCode
from pynput.mouse import Button

from macro_app.events import ActionType, MacroAction


def _parse_button(name: str) -> Button:
    mapping = {
        "left": Button.left,
        "right": Button.right,
        "middle": Button.middle,
        "x1": Button.x1,
        "x2": Button.x2,
    }
    return mapping.get(name.lower(), Button.left)


def _parse_key(name: str):
    if not name:
        return None
    special = {
        "space": Key.space,
        "enter": Key.enter,
        "tab": Key.tab,
        "esc": Key.esc,
        "escape": Key.esc,
        "shift": Key.shift,
        "shift_r": Key.shift_r,
        "ctrl": Key.ctrl,
        "ctrl_l": Key.ctrl_l,
        "ctrl_r": Key.ctrl_r,
        "alt": Key.alt,
        "alt_l": Key.alt_l,
        "alt_r": Key.alt_r,
        "backspace": Key.backspace,
        "delete": Key.delete,
        "up": Key.up,
        "down": Key.down,
        "left": Key.left,
        "right": Key.right,
        "home": Key.home,
        "end": Key.end,
        "page_up": Key.page_up,
        "page_down": Key.page_down,
        "caps_lock": Key.caps_lock,
        "f1": Key.f1,
        "f2": Key.f2,
        "f3": Key.f3,
        "f4": Key.f4,
        "f5": Key.f5,
        "f6": Key.f6,
        "f7": Key.f7,
        "f8": Key.f8,
        "f9": Key.f9,
        "f10": Key.f10,
        "f11": Key.f11,
        "f12": Key.f12,
    }
    lower = name.lower()
    if lower in special:
        return special[lower]
    if len(name) == 1:
        return KeyCode.from_char(name)
    if name.isdigit():
        return KeyCode.from_vk(int(name))
    try:
        return getattr(Key, lower)
    except AttributeError:
        return KeyCode.from_char(name[0]) if name else None


class MacroPlayer:
    """별도 스레드에서 호출 가능한 재생기. stop_event로 즉시 중단."""

    def __init__(self) -> None:
        self._mouse = mouse.Controller()
        self._keyboard = keyboard.Controller()

    def play_once(
        self,
        actions: list[MacroAction],
        stop_event: threading.Event | None = None,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> bool:
        """한 사이클 재생. stop_event가 설정되면 False 반환."""
        total = len(actions)
        prev_type = ""
        for index, action in enumerate(actions):
            if stop_event and stop_event.is_set():
                return False
            # 연속 이동은 마지막 좌표만 적용 (중간 sleep 생략 가능)
            if action.action_type == ActionType.MOUSE_MOVE.value and prev_type == ActionType.MOUSE_MOVE.value:
                if action.delay > 0 and not self._interruptible_sleep(action.delay, stop_event):
                    return False
                if stop_event and stop_event.is_set():
                    return False
                self._execute(action)
                prev_type = action.action_type
                if on_progress:
                    on_progress(index + 1, total)
                continue
            if action.delay > 0:
                if not self._interruptible_sleep(action.delay, stop_event):
                    return False
            if stop_event and stop_event.is_set():
                return False
            self._execute(action)
            prev_type = action.action_type
            if on_progress:
                on_progress(index + 1, total)
        return True

    def _interruptible_sleep(
        self, duration: float, stop_event: threading.Event | None
    ) -> bool:
        """짧은 간격으로 나눠 sleep하여 중단에 빠르게 반응."""
        end = time.perf_counter() + duration
        while time.perf_counter() < end:
            if stop_event and stop_event.is_set():
                return False
            remaining = end - time.perf_counter()
            time.sleep(min(0.01, max(0.0, remaining)))
        return True

    def _execute(self, action: MacroAction) -> None:
        t = action.action_type
        if t == ActionType.MOUSE_MOVE.value:
            if action.x is not None and action.y is not None:
                self._mouse.position = (action.x, action.y)
        elif t == ActionType.MOUSE_CLICK.value:
            if action.x is not None and action.y is not None:
                self._mouse.position = (action.x, action.y)
            btn = _parse_button(action.button or "left")
            if action.pressed:
                self._mouse.press(btn)
            else:
                self._mouse.release(btn)
        elif t == ActionType.MOUSE_SCROLL.value:
            if action.x is not None and action.y is not None:
                self._mouse.position = (action.x, action.y)
            self._mouse.scroll(action.dx or 0, action.dy or 0)
        elif t == ActionType.KEY_PRESS.value:
            key = _parse_key(action.key or "")
            if key is not None:
                self._keyboard.press(key)
        elif t == ActionType.KEY_RELEASE.value:
            key = _parse_key(action.key or "")
            if key is not None:
                self._keyboard.release(key)
