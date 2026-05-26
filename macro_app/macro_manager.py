"""스레드 기반 매크로 실행 및 트리거 감지 (3가지 모드)."""

from __future__ import annotations

import threading
from enum import Enum
from typing import Callable

from pynput import keyboard, mouse

from macro_app.events import ExecutionMode, MacroAction, TriggerBinding
from macro_app.player import MacroPlayer
from macro_app.recorder import _button_to_str, _key_to_str


class MacroState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    ARMED = "armed"


class MacroManager:
    """
    매크로 재생은 워커 스레드에서 수행.
    트리거 감지는 별도 리스너 스레드에서 수행하여 GUI 및 중단 입력이 블로킹되지 않음.
    """

    def __init__(
        self,
        on_state_change: Callable[[MacroState, str], None] | None = None,
    ) -> None:
        self._actions: list[MacroAction] = []
        self._trigger = TriggerBinding(kind="keyboard", key="f8")
        self._mode = ExecutionMode.ONCE
        self._armed = False
        self._state = MacroState.IDLE
        self._on_state_change = on_state_change

        self._player = MacroPlayer()
        self._stop_event = threading.Event()
        self._hold_active = threading.Event()
        self._toggle_active = False
        self._worker: threading.Thread | None = None
        self._trigger_lock = threading.Lock()

        self._mouse_listener: mouse.Listener | None = None
        self._keyboard_listener: keyboard.Listener | None = None
        self._pressed_keys: set[str] = set()
        self._pressed_buttons: set[str] = set()

    @property
    def actions(self) -> list[MacroAction]:
        return list(self._actions)

    def set_actions(self, actions: list[MacroAction]) -> None:
        self._actions = list(actions)

    @property
    def trigger(self) -> TriggerBinding:
        return self._trigger

    def set_trigger(self, trigger: TriggerBinding) -> None:
        self._trigger = trigger

    @property
    def mode(self) -> ExecutionMode:
        return self._mode

    def set_mode(self, mode: ExecutionMode) -> None:
        self._mode = mode

    @property
    def is_armed(self) -> bool:
        return self._armed

    @property
    def state(self) -> MacroState:
        return self._state

    def _notify(self, state: MacroState, message: str) -> None:
        self._state = state
        if self._on_state_change:
            self._on_state_change(state, message)

    def arm(self) -> None:
        if self._armed:
            return
        if not self._actions:
            self._notify(MacroState.IDLE, "재생할 동작이 없습니다.")
            return
        self._armed = True
        self._toggle_active = False
        self._hold_active.clear()
        self._stop_event.clear()
        self._start_trigger_listeners()
        self._notify(MacroState.ARMED, f"대기 중 — {self._trigger.display_text()}")

    def disarm(self) -> None:
        self._armed = False
        self._request_stop()
        self._stop_trigger_listeners()
        self._notify(MacroState.IDLE, "비활성화됨")

    def _request_stop(self) -> None:
        self._stop_event.set()
        self._hold_active.clear()

    def _start_trigger_listeners(self) -> None:
        self._stop_trigger_listeners()
        self._mouse_listener = mouse.Listener(
            on_click=self._on_trigger_mouse,
        )
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_trigger_key_press,
            on_release=self._on_trigger_key_release,
        )
        self._mouse_listener.start()
        self._keyboard_listener.start()

    def _stop_trigger_listeners(self) -> None:
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
        self._pressed_keys.clear()
        self._pressed_buttons.clear()

    def _matches_trigger_key(self, key_str: str) -> bool:
        return (
            self._trigger.kind == "keyboard"
            and self._trigger.key
            and key_str.lower() == self._trigger.key.lower()
        )

    def _matches_trigger_button(self, button_str: str) -> bool:
        return (
            self._trigger.kind == "mouse"
            and self._trigger.button
            and button_str.lower() == self._trigger.button.lower()
        )

    def _on_trigger_key_press(self, key) -> None:
        if not self._armed:
            return
        key_str = _key_to_str(key)
        with self._trigger_lock:
            if key_str in self._pressed_keys:
                return
            self._pressed_keys.add(key_str)
        if not self._matches_trigger_key(key_str):
            return
        self._handle_trigger_press()

    def _on_trigger_key_release(self, key) -> None:
        key_str = _key_to_str(key)
        with self._trigger_lock:
            self._pressed_keys.discard(key_str)
        if not self._armed or not self._matches_trigger_key(key_str):
            return
        self._handle_trigger_release()

    def _on_trigger_mouse(self, x, y, button, pressed) -> None:
        if not self._armed:
            return
        btn_str = _button_to_str(button)
        with self._trigger_lock:
            if pressed:
                if btn_str in self._pressed_buttons:
                    return
                self._pressed_buttons.add(btn_str)
            else:
                self._pressed_buttons.discard(btn_str)
        if not self._matches_trigger_button(btn_str):
            return
        if pressed:
            self._handle_trigger_press()
        else:
            self._handle_trigger_release()

    def _handle_trigger_press(self) -> None:
        mode = self._mode
        if mode == ExecutionMode.ONCE:
            if self._worker and self._worker.is_alive():
                return
            self._start_worker(run_once=True)
        elif mode == ExecutionMode.HOLD:
            self._hold_active.set()
            self._stop_event.clear()
            if not (self._worker and self._worker.is_alive()):
                self._start_worker(run_once=False)
        elif mode == ExecutionMode.TOGGLE:
            if self._toggle_active:
                self._toggle_active = False
                self._request_stop()
                self._notify(MacroState.ARMED, "토글 중지")
            else:
                self._toggle_active = True
                self._stop_event.clear()
                if not (self._worker and self._worker.is_alive()):
                    self._start_worker(run_once=False)
                    self._notify(MacroState.RUNNING, "토글 반복 실행 중")

    def _handle_trigger_release(self) -> None:
        if self._mode == ExecutionMode.HOLD:
            self._hold_active.clear()
            self._request_stop()
            self._notify(MacroState.ARMED, "홀드 해제 — 중지")

    def _start_worker(self, run_once: bool) -> None:
        self._worker = threading.Thread(
            target=self._worker_loop,
            args=(run_once,),
            daemon=True,
            name="MacroWorker",
        )
        self._worker.start()

    def _worker_loop(self, run_once: bool) -> None:
        self._notify(MacroState.RUNNING, "매크로 실행 중")
        try:
            while not self._stop_event.is_set():
                completed = self._player.play_once(
                    self._actions,
                    stop_event=self._stop_event,
                )
                if run_once or self._stop_event.is_set():
                    break
                if self._mode == ExecutionMode.HOLD and not self._hold_active.is_set():
                    break
                if self._mode == ExecutionMode.TOGGLE and not self._toggle_active:
                    break
                if not completed:
                    break
        finally:
            self._stop_event.clear()
            if self._armed:
                msg = "대기 중" if self._mode != ExecutionMode.TOGGLE or not self._toggle_active else ""
                self._notify(
                    MacroState.ARMED,
                    f"{self._trigger.display_text()} — {msg}".strip(" —"),
                )
            else:
                self._notify(MacroState.IDLE, "비활성화됨")
