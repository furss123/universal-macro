"""tkinter GUI — 녹화, 편집, 트리거, 실행 모드 연결."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

from pynput import keyboard, mouse

from macro_app.events import (
    ActionType,
    ExecutionMode,
    MacroAction,
    TriggerBinding,
    actions_from_json,
    actions_to_json,
)
from macro_app.macro_manager import MacroManager, MacroState
from macro_app.recorder import MacroRecorder, _button_to_str, _key_to_str, compress_actions

# 컴팩트 테마 (추가 의존성 없음)
_BG = "#f4f5f7"
_SURFACE = "#ffffff"
_TEXT = "#1a1d21"
_MUTED = "#5c6370"
_ACCENT = "#3b6fd9"
_ACCENT_HOVER = "#2f5bb5"
_BORDER = "#d8dce3"
_RECORD = "#c0392b"
_ARMED = "#1e7a4c"


class MacroApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("매크로")
        self.configure(bg=_BG)
        self.geometry("645x624")
        self.minsize(645, 360)

        self._recorder = MacroRecorder(on_action=self._on_action_recorded)
        self._manager = MacroManager(on_state_change=self._on_manager_state)
        self._capture_trigger = False
        self._trigger_capture_listeners: list = []

        self._checked: set[int] = set()
        self._select_all_var = tk.BooleanVar(value=False)
        self._selected_index: int | None = None
        self._recording_ui = False
        self._tree_display_rows = 5
        self._resize_after_id: str | None = None

        self._setup_theme()
        self._build_ui()
        self._refresh_action_list()

    def _setup_theme(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        default = tkfont.nametofont("TkDefaultFont")
        default.configure(size=9)
        tkfont.nametofont("TkTextFont").configure(size=9)

        style.configure(".", background=_BG, foreground=_TEXT, font=("", 9))
        style.configure("TFrame", background=_BG)
        style.configure("Card.TFrame", background=_SURFACE)
        style.configure(
            "Card.TLabelframe",
            background=_SURFACE,
            bordercolor=_BORDER,
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "Card.TLabelframe.Label",
            background=_SURFACE,
            foreground=_TEXT,
            font=("", 9, "bold"),
        )
        style.configure("TLabel", background=_BG, foreground=_TEXT)
        style.configure("Card.TLabel", background=_SURFACE, foreground=_TEXT)
        style.configure("Muted.TLabel", background=_BG, foreground=_MUTED, font=("", 8))
        style.configure("CardMuted.TLabel", background=_SURFACE, foreground=_MUTED, font=("", 8))
        style.configure("TButton", padding=(8, 4))
        style.configure("Accent.TButton", padding=(10, 5))
        style.map("Accent.TButton", background=[("active", _ACCENT_HOVER)])
        style.configure(
            "Accent.TButton",
            background=_ACCENT,
            foreground="white",
            borderwidth=0,
            focuscolor="none",
        )
        style.configure(
            "Record.TButton",
            background=_RECORD,
            foreground="white",
            borderwidth=0,
            focuscolor="none",
        )
        style.map("Record.TButton", background=[("active", "#a93226")])
        style.configure("TEntry", padding=3)
        style.configure("Treeview", rowheight=22, font=("", 9))
        style.configure("Treeview.Heading", font=("", 9, "bold"), padding=3)
        style.configure("TRadiobutton", background=_SURFACE)
        style.configure("TCheckbutton", background=_SURFACE)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        main = ttk.Frame(self, padding=(8, 6))
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        # --- 녹화 ---
        rec = ttk.LabelFrame(main, text=" 녹화 ", style="Card.TLabelframe", padding=6)
        rec.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        rec_inner = ttk.Frame(rec, style="Card.TFrame")
        rec_inner.pack(fill=tk.X)

        self._btn_record = ttk.Button(
            rec_inner, text="● 녹화", style="Record.TButton", command=self._toggle_recording, width=9
        )
        self._btn_record.pack(side=tk.LEFT)
        for txt, cmd, w in (
            ("비우기", self._clear_actions, 7),
            ("저장", self._save_macro, 6),
            ("불러오기", self._load_macro, 8),
        ):
            ttk.Button(rec_inner, text=txt, command=cmd, width=w).pack(side=tk.LEFT, padx=(4, 0))
        self._lbl_record = ttk.Label(rec_inner, text="대기", style="CardMuted.TLabel")
        self._lbl_record.pack(side=tk.RIGHT)

        rec_opts = ttk.Frame(rec, style="Card.TFrame")
        rec_opts.pack(fill=tk.X, pady=(5, 0))
        self._record_move_var = tk.BooleanVar(value=True)
        self._chk_record_move = ttk.Checkbutton(
            rec_opts,
            text="마우스 이동 기록",
            variable=self._record_move_var,
            command=self._apply_record_options,
            style="TCheckbutton",
        )
        self._chk_record_move.pack(side=tk.LEFT)
        ttk.Label(
            rec_opts,
            text="(끄면 클릭·키·스크롤만)",
            style="CardMuted.TLabel",
        ).pack(side=tk.LEFT, padx=(6, 0))

        # --- 동작 목록 ---
        lst = ttk.LabelFrame(main, text=" 동작 목록 ", style="Card.TLabelframe", padding=6)
        lst.grid(row=1, column=0, sticky="nsew", pady=(0, 5))
        lst.columnconfigure(0, weight=1)
        lst.rowconfigure(1, weight=1)

        head = ttk.Frame(lst, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Checkbutton(
            head,
            text="전체 선택",
            variable=self._select_all_var,
            command=self._on_select_all,
            style="TCheckbutton",
        ).pack(side=tk.LEFT)

        self._list_body = ttk.Frame(lst, style="Card.TFrame")
        self._list_body.grid(row=1, column=0, sticky="nsew")
        self._list_body.columnconfigure(0, weight=1)
        self._list_body.rowconfigure(0, weight=1)

        cols = ("sel", "num", "action")
        self._tree = ttk.Treeview(
            self._list_body,
            columns=cols,
            show="headings",
            height=self._tree_display_rows,
            selectmode="browse",
        )
        self._tree.heading("sel", text="✓")
        self._tree.heading("num", text="#")
        self._tree.heading("action", text="동작")
        self._tree.column("sel", width=28, anchor=tk.CENTER, stretch=False)
        self._tree.column("num", width=32, anchor=tk.CENTER, stretch=False)
        self._tree.column("action", width=200, anchor=tk.W, stretch=True)
        scroll = ttk.Scrollbar(self._list_body, orient=tk.VERTICAL, command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self._tree.bind("<Button-1>", self._on_tree_click)
        self._tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self._list_body.bind("<Configure>", self._on_list_body_resize)

        edit = ttk.Frame(lst, style="Card.TFrame")
        edit.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        ttk.Button(edit, text="지연 일괄수정", command=self._edit_delay_batch, width=12).pack(
            side=tk.LEFT
        )
        ttk.Button(edit, text="추가", command=self._add_action_dialog, width=6).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(edit, text="삭제", command=self._delete_checked_or_selected, width=6).pack(
            side=tk.LEFT, padx=(4, 0)
        )
        ttk.Button(edit, text="▲", command=lambda: self._move_selected(-1), width=3).pack(
            side=tk.LEFT, padx=(8, 0)
        )
        ttk.Button(edit, text="▼", command=lambda: self._move_selected(1), width=3).pack(side=tk.LEFT, padx=(2, 0))

        # --- 실행 설정 ---
        ctrl = ttk.LabelFrame(main, text=" 실행 ", style="Card.TLabelframe", padding=6)
        ctrl.grid(row=2, column=0, sticky="ew")

        row1 = ttk.Frame(ctrl, style="Card.TFrame")
        row1.pack(fill=tk.X)
        ttk.Label(row1, text="트리거", style="Card.TLabel", width=7).pack(side=tk.LEFT)
        self._lbl_trigger = ttk.Label(row1, text="F8", style="Card.TLabel")
        self._lbl_trigger.pack(side=tk.LEFT, padx=(0, 6))
        self._btn_set_trigger = ttk.Button(row1, text="지정", command=self._start_trigger_capture, width=6)
        self._btn_set_trigger.pack(side=tk.LEFT)

        row2 = ttk.Frame(ctrl, style="Card.TFrame")
        row2.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(row2, text="모드", style="Card.TLabel", width=7).pack(side=tk.LEFT)
        self._mode_var = tk.StringVar(value=ExecutionMode.ONCE.value)
        for mode, label in (
            (ExecutionMode.ONCE, "1회"),
            (ExecutionMode.HOLD, "홀드"),
            (ExecutionMode.TOGGLE, "토글"),
        ):
            ttk.Radiobutton(
                row2,
                text=label,
                variable=self._mode_var,
                value=mode.value,
                command=self._on_mode_change,
            ).pack(side=tk.LEFT, padx=(0, 10))

        row3 = ttk.Frame(ctrl, style="Card.TFrame")
        row3.pack(fill=tk.X, pady=(6, 0))
        self._btn_arm = ttk.Button(
            row3, text="활성화", style="Accent.TButton", command=self._toggle_arm, width=10
        )
        self._btn_arm.pack(side=tk.LEFT)
        self._lbl_status = ttk.Label(row3, text="비활성", style="CardMuted.TLabel")
        self._lbl_status.pack(side=tk.LEFT, padx=(10, 0))

        ttk.Label(
            main,
            text="체크 후 「지연 일괄수정」 · 활성화 후 다른 창에서 트리거 사용",
            style="Muted.TLabel",
        ).grid(row=3, column=0, sticky="w", pady=(4, 0))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._update_tree_height)

    def _on_list_body_resize(self, _event=None) -> None:
        if self._resize_after_id:
            self.after_cancel(self._resize_after_id)
        self._resize_after_id = self.after(40, self._update_tree_height)

    def _update_tree_height(self) -> None:
        self._resize_after_id = None
        try:
            h = self._list_body.winfo_height()
        except tk.TclError:
            return
        if h < 24:
            return
        row_h = 22
        heading_h = 24
        rows = max(2, (h - heading_h) // row_h)
        if rows != self._tree_display_rows:
            self._tree_display_rows = rows
            self._tree.configure(height=rows)

    def _chk_mark(self, index: int) -> str:
        return "☑" if index in self._checked else "☐"

    def _on_tree_click(self, event) -> None:
        region = self._tree.identify_region(event.x, event.y)
        if region != "cell":
            return
        col = self._tree.identify_column(event.x)
        row = self._tree.identify_row(event.y)
        if not row or col != "#1":
            return
        idx = int(row)
        if idx in self._checked:
            self._checked.discard(idx)
        else:
            self._checked.add(idx)
        self._tree.set(row, "sel", self._chk_mark(idx))
        self._sync_select_all_var()

    def _on_tree_select(self, _event=None) -> None:
        sel = self._tree.selection()
        if sel:
            self._selected_index = int(sel[0])

    def _actions(self) -> list[MacroAction]:
        return self._recorder.actions

    def _set_actions(self, actions: list[MacroAction]) -> None:
        actions = compress_actions(actions)
        self._recorder.set_actions(actions)
        self._manager.set_actions(actions)
        self._refresh_action_list()

    def _checked_indices(self) -> list[int]:
        return sorted(self._checked)

    def _on_select_all(self) -> None:
        actions = self._actions()
        if self._select_all_var.get():
            self._checked = set(range(len(actions)))
        else:
            self._checked.clear()
        self._refresh_action_list(keep_checks=True)

    def _sync_select_all_var(self) -> None:
        n = len(self._actions())
        self._select_all_var.set(n > 0 and len(self._checked) == n)

    def _refresh_action_list(self, *, keep_checks: bool = False) -> None:
        actions = self._actions()
        if not keep_checks:
            self._checked.clear()
            self._select_all_var.set(False)
        else:
            self._checked = {i for i in self._checked if i < len(actions)}
        self._selected_index = None

        self._tree.delete(*self._tree.get_children())
        for i, action in enumerate(actions):
            self._tree.insert(
                "",
                tk.END,
                iid=str(i),
                values=(self._chk_mark(i), i + 1, action.display_text()),
            )
        self._manager.set_actions(actions)
        self._sync_select_all_var()

    def _apply_record_options(self) -> None:
        self._recorder.record_mouse_move = self._record_move_var.get()

    def _on_action_recorded(self, action: MacroAction) -> None:
        def update() -> None:
            if not self._recorder.is_recording:
                return
            idx = len(self._actions()) - 1
            self._tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(self._chk_mark(idx), idx + 1, action.display_text()),
            )
            self._tree.see(str(idx))
            self._lbl_record.config(text=f"녹화 중 · {idx + 1}개")

        self.after(0, update)

    def _set_record_options_state(self, *, recording: bool) -> None:
        state = tk.DISABLED if recording else tk.NORMAL
        self._chk_record_move.config(state=state)

    def _toggle_recording(self) -> None:
        if self._recorder.is_recording:
            self._recording_ui = False
            self._recorder.stop()
            self._btn_record.config(text="● 녹화")
            self._set_record_options_state(recording=False)
            self._refresh_action_list()
            n = len(self._actions())
            self._lbl_record.config(text=f"완료 · {n}개")
        else:
            if self._manager.is_armed:
                messagebox.showwarning("경고", "활성화 중에는 녹화할 수 없습니다.")
                return
            self._apply_record_options()
            self._recording_ui = True
            self._set_record_options_state(recording=True)
            self._recorder.start()
            self._btn_record.config(text="■ 중지")
            n = len(self._actions())
            self._lbl_record.config(text=f"녹화 중 · {n}개")

    def _clear_actions(self) -> None:
        if messagebox.askyesno("확인", "모든 동작을 삭제할까요?"):
            self._recorder.clear()
            self._refresh_action_list()

    def _edit_delay_batch(self) -> None:
        indices = self._checked_indices()
        if not indices and self._selected_index is not None:
            indices = [self._selected_index]
        if not indices:
            messagebox.showinfo("안내", "체크하거나 항목을 클릭해 선택하세요.")
            return

        actions = self._actions()
        sample = actions[indices[0]].delay
        title = "지연 일괄 수정"
        msg = f"선택 {len(indices)}개 항목의 지연(초):"
        value = simpledialog.askfloat(title, msg, initialvalue=sample, minvalue=0.0, parent=self)
        if value is None:
            return
        for i in indices:
            actions[i].delay = value
        self._set_actions(actions)

    def _delete_checked_or_selected(self) -> None:
        indices = sorted(self._checked_indices(), reverse=True)
        if not indices and self._selected_index is not None:
            indices = [self._selected_index]
        if not indices:
            messagebox.showinfo("안내", "삭제할 항목을 체크하거나 클릭하세요.")
            return
        if len(indices) > 1 and not messagebox.askyesno("확인", f"{len(indices)}개 항목을 삭제할까요?"):
            return
        actions = self._actions()
        for i in indices:
            del actions[i]
        self._set_actions(actions)

    def _move_selected(self, delta: int) -> None:
        idx = self._selected_index
        if idx is None:
            checked = self._checked_indices()
            if len(checked) == 1:
                idx = checked[0]
            else:
                messagebox.showinfo("안내", "이동할 항목을 클릭해 선택하세요.")
                return
        new_idx = idx + delta
        actions = self._actions()
        if new_idx < 0 or new_idx >= len(actions):
            return
        actions[idx], actions[new_idx] = actions[new_idx], actions[idx]
        self._set_actions(actions)
        self._selected_index = new_idx
        self._tree.selection_set(str(new_idx))
        self._tree.see(str(new_idx))

    def _add_action_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("동작 추가")
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(bg=_BG)

        ttk.Label(dlg, text="유형").grid(row=0, column=0, padx=8, pady=5, sticky=tk.W)
        type_var = tk.StringVar(value=ActionType.MOUSE_CLICK.value)
        ttk.Combobox(
            dlg,
            textvariable=type_var,
            values=[m.value for m in ActionType],
            state="readonly",
            width=16,
        ).grid(row=0, column=1, padx=8, pady=5)

        ttk.Label(dlg, text="지연(초)").grid(row=1, column=0, padx=8, pady=4, sticky=tk.W)
        delay_var = tk.StringVar(value="0.1")
        ttk.Entry(dlg, textvariable=delay_var, width=18).grid(row=1, column=1, padx=8, pady=4)

        ttk.Label(dlg, text="X / Y").grid(row=2, column=0, padx=8, pady=4, sticky=tk.W)
        xy = ttk.Frame(dlg)
        xy.grid(row=2, column=1, padx=8, pady=4, sticky=tk.W)
        x_var = tk.StringVar(value="0")
        y_var = tk.StringVar(value="0")
        ttk.Entry(xy, textvariable=x_var, width=8).pack(side=tk.LEFT)
        ttk.Entry(xy, textvariable=y_var, width=8).pack(side=tk.LEFT, padx=(4, 0))

        ttk.Label(dlg, text="버튼/키").grid(row=3, column=0, padx=8, pady=4, sticky=tk.W)
        key_var = tk.StringVar(value="left")
        ttk.Entry(dlg, textvariable=key_var, width=18).grid(row=3, column=1, padx=8, pady=4)

        pressed_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(dlg, text="누름", variable=pressed_var).grid(row=4, column=1, padx=8, sticky=tk.W)

        def add() -> None:
            try:
                delay = float(delay_var.get())
                x = int(x_var.get())
                y = int(y_var.get())
            except ValueError:
                messagebox.showerror("오류", "숫자 형식이 올바르지 않습니다.", parent=dlg)
                return
            atype = type_var.get()
            actions = self._actions()
            action = MacroAction(action_type=atype, delay=delay, x=x, y=y)
            if atype == ActionType.MOUSE_CLICK.value:
                action.button = key_var.get()
                action.pressed = pressed_var.get()
            elif atype in (ActionType.KEY_PRESS.value, ActionType.KEY_RELEASE.value):
                action.key = key_var.get()
            elif atype == ActionType.MOUSE_SCROLL.value:
                action.dx = x
                action.dy = y
            actions.append(action)
            self._set_actions(actions)
            dlg.destroy()

        ttk.Button(dlg, text="추가", style="Accent.TButton", command=add).grid(
            row=5, column=0, columnspan=2, pady=10
        )

    def _start_trigger_capture(self) -> None:
        if self._capture_trigger:
            return
        self._capture_trigger = True
        self._btn_set_trigger.config(text="…")
        self._lbl_trigger.config(text="입력 대기")

        def on_key(key):
            if not self._capture_trigger:
                return False
            binding = TriggerBinding(kind="keyboard", key=_key_to_str(key))
            self.after(0, lambda: self._finish_trigger_capture(binding))

        def on_click(x, y, button, pressed):
            if not self._capture_trigger or not pressed:
                return
            binding = TriggerBinding(kind="mouse", button=_button_to_str(button))
            self.after(0, lambda: self._finish_trigger_capture(binding))

        kl = keyboard.Listener(on_press=on_key)
        ml = mouse.Listener(on_click=on_click)
        kl.start()
        ml.start()
        self._trigger_capture_listeners = [kl, ml]

    def _finish_trigger_capture(self, binding: TriggerBinding) -> None:
        self._capture_trigger = False
        for listener in self._trigger_capture_listeners:
            listener.stop()
        self._trigger_capture_listeners.clear()
        self._manager.set_trigger(binding)
        self._btn_set_trigger.config(text="지정")
        self._lbl_trigger.config(text=binding.display_text().replace("키보드: ", "").replace("마우스: ", ""))

    def _on_mode_change(self) -> None:
        self._manager.set_mode(ExecutionMode(self._mode_var.get()))

    def _toggle_arm(self) -> None:
        if self._recorder.is_recording:
            messagebox.showwarning("경고", "녹화를 먼저 중지하세요.")
            return
        if self._manager.is_armed:
            self._manager.disarm()
            self._btn_arm.config(text="활성화")
        else:
            self._on_mode_change()
            self._manager.arm()
            self._btn_arm.config(text="비활성화")

    def _on_manager_state(self, state: MacroState, message: str) -> None:
        def update() -> None:
            short = message[:36] + "…" if len(message) > 36 else message
            self._lbl_status.config(text=f"{state.value} · {short}")

        self.after(0, update)

    def _save_macro(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(actions_to_json(self._actions()))
        messagebox.showinfo("저장", "저장했습니다.")

    def _load_macro(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            actions = actions_from_json(f.read())
        self._set_actions(actions)
        messagebox.showinfo("불러오기", f"{len(actions)}개 불러옴")

    def _on_close(self) -> None:
        if self._resize_after_id:
            self.after_cancel(self._resize_after_id)
        if self._recorder.is_recording:
            self._recorder.stop()
        if self._manager.is_armed:
            self._manager.disarm()
        self.destroy()


def run_app() -> None:
    app = MacroApp()
    app.mainloop()
