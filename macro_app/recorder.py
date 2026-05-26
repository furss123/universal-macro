"""pynput 기반 마우스/키보드 이벤트 녹화."""

from __future__ import annotations

import threading
import time
from typing import Callable

from pynput import keyboard, mouse

from macro_app.events import ActionType, MacroAction

# 마우스 정지 후 이 시간이 지나면 '한 번의 이동'으로 기록
_MOVE_IDLE_SEC = 0.06


def _key_to_str(key) -> str:
    if key is None:
        return ""
    if isinstance(key, keyboard.KeyCode):
        return key.char if key.char else repr(key.vk)
    return str(key).replace("Key.", "")


def _button_to_str(button) -> str:
    if button is None:
        return ""
    return str(button).replace("Button.", "")


def compress_actions(actions: list[MacroAction]) -> list[MacroAction]:
    """연속 마우스 이동·동일 좌표 이동을 병합 (저사양·구버전 기록 호환)."""
    if not actions:
        return []
    out: list[MacroAction] = []
    for action in actions:
        if (
            out
            and action.action_type == ActionType.MOUSE_MOVE.value
            and out[-1].action_type == ActionType.MOUSE_MOVE.value
        ):
            prev = out[-1]
            if prev.x == action.x and prev.y == action.y:
                prev.delay += action.delay
            else:
                prev.x, prev.y = action.x, action.y
                prev.delay += action.delay
            continue
        out.append(
            MacroAction(
                action_type=action.action_type,
                delay=action.delay,
                x=action.x,
                y=action.y,
                button=action.button,
                pressed=action.pressed,
                dx=action.dx,
                dy=action.dy,
                key=action.key,
            )
        )
    return out


class MacroRecorder:
    """마우스 이동은 정지 시점 좌표로 1회만 기록. 클릭/키는 즉시 기록."""

    def __init__(
        self,
        on_action: Callable[[MacroAction], None] | None = None,
        on_count_change: Callable[[int], None] | None = None,
    ) -> None:
        self._actions: list[MacroAction] = []
        self._on_action = on_action
        self._on_count_change = on_count_change
        self._recording = False
        self._last_time: float | None = None
        self._lock = threading.Lock()
        self._mouse_listener: mouse.Listener | None = None
        self._keyboard_listener: keyboard.Listener | None = None

        self._pending_move: tuple[int, int] | None = None
        self._move_timer: threading.Timer | None = None
        self._timer_lock = threading.Lock()
        self.record_mouse_move = True

    @property
    def actions(self) -> list[MacroAction]:
        with self._lock:
            return list(self._actions)

    def set_actions(self, actions: list[MacroAction]) -> None:
        with self._lock:
            self._actions = list(actions)
        self._notify_count()

    def clear(self) -> None:
        with self._lock:
            self._actions.clear()
        self._notify_count()

    @property
    def is_recording(self) -> bool:
        return self._recording

    def _elapsed_delay(self) -> float:
        now = time.perf_counter()
        if self._last_time is None:
            self._last_time = now
            return 0.0
        delay = now - self._last_time
        self._last_time = now
        return max(0.0, delay)

    def _append(self, action: MacroAction, *, notify: bool = True) -> None:
        with self._lock:
            self._actions.append(action)
        if notify:
            if self._on_action:
                self._on_action(action)
            self._notify_count()

    def _notify_count(self) -> None:
        if self._on_count_change:
            with self._lock:
                n = len(self._actions)
            self._on_count_change(n)

    def _cancel_move_timer(self) -> None:
        with self._timer_lock:
            if self._move_timer:
                self._move_timer.cancel()
                self._move_timer = None

    def _schedule_move_flush(self) -> None:
        self._cancel_move_timer()
        timer = threading.Timer(_MOVE_IDLE_SEC, self._flush_pending_move)
        timer.daemon = True
        with self._timer_lock:
            self._move_timer = timer
        timer.start()

    def _clear_pending_move(self) -> None:
        """클릭/키 입력 시: 이동은 해당 이벤트 좌표로 처리되므로 별도 이동 미기록."""
        self._cancel_move_timer()
        self._pending_move = None

    def _flush_pending_move(self) -> None:
        if not self._recording or not self.record_mouse_move:
            return
        pos = self._pending_move
        self._pending_move = None
        if pos is None:
            return
        x, y = pos
        with self._lock:
            if self._actions:
                last = self._actions[-1]
                if (
                    last.action_type == ActionType.MOUSE_MOVE.value
                    and last.x == x
                    and last.y == y
                ):
                    return
        delay = self._elapsed_delay()
        self._append(
            MacroAction(
                action_type=ActionType.MOUSE_MOVE.value,
                delay=delay,
                x=x,
                y=y,
            )
        )

    def start(self) -> None:
        if self._recording:
            return
        self._recording = True
        self._last_time = None
        self._pending_move = None
        self._cancel_move_timer()

        move_cb = self._on_move if self.record_mouse_move else None
        self._mouse_listener = mouse.Listener(
            on_move=move_cb,
            on_click=self._on_click,
            on_scroll=self._on_scroll,
        )
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        self._mouse_listener.start()
        self._keyboard_listener.start()

    def stop(self) -> list[MacroAction]:
        self._recording = False
        if self.record_mouse_move:
            self._flush_pending_move()
        else:
            self._clear_pending_move()
        self._cancel_move_timer()
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
        with self._lock:
            self._actions = compress_actions(self._actions)
        self._notify_count()
        return self.actions

    def _on_move(self, x: int, y: int) -> None:
        if not self._recording or not self.record_mouse_move:
            return
        self._pending_move = (x, y)
        self._schedule_move_flush()

    def _on_click(self, x: int, y: int, button, pressed: bool) -> None:
        if not self._recording:
            return
        self._clear_pending_move()
        delay = self._elapsed_delay()
        self._append(
            MacroAction(
                action_type=ActionType.MOUSE_CLICK.value,
                delay=delay,
                x=x,
                y=y,
                button=_button_to_str(button),
                pressed=pressed,
            )
        )

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        if not self._recording:
            return
        if self.record_mouse_move:
            self._flush_pending_move()
        self._clear_pending_move()
        delay = self._elapsed_delay()
        self._append(
            MacroAction(
                action_type=ActionType.MOUSE_SCROLL.value,
                delay=delay,
                x=x,
                y=y,
                dx=dx,
                dy=dy,
            )
        )

    def _on_key_press(self, key) -> None:
        if not self._recording:
            return
        if self.record_mouse_move:
            self._flush_pending_move()
        self._clear_pending_move()
        delay = self._elapsed_delay()
        self._append(
            MacroAction(
                action_type=ActionType.KEY_PRESS.value,
                delay=delay,
                key=_key_to_str(key),
            )
        )

    def _on_key_release(self, key) -> None:
        if not self._recording:
            return
        if self.record_mouse_move:
            self._flush_pending_move()
        self._clear_pending_move()
        delay = self._elapsed_delay()
        self._append(
            MacroAction(
                action_type=ActionType.KEY_RELEASE.value,
                delay=delay,
                key=_key_to_str(key),
            )
        )
