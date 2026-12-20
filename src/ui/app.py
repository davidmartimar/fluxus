"""
Main application window for FLUXUS.

A borderless, always-on-top floating widget built with CustomTkinter.
Draggable via click-and-drag on the title bar.
The record button toggles between idle and recording states. Push-to-talk: holding
the hotkey, the record button or Space (when FLUXUS has focus) for longer than
settings.HOLD_SECONDS records until it is released; a short press toggles.
A collapsible mic picker shows the active input device and lets the user pick another.
The transcript stays visible until the next recording starts. The pipeline copies it
(and pastes it if the "Pegar" switch in the title bar is on); Copiar copies it again.
Compact mode (— in the title bar) shrinks the window to a single round record button:
click = record/stop, drag = move, right-click = menu (⚡ command mode ↔ dictation, the
☰ commands, expand back to the full view). The button colour
shows the state (idle / recording / processing) and flashes on success or error.
While recording, a level meter (bar in the full view, ring in compact mode) shows the
mic is picking up sound, the record button shows the elapsed time, and recording stops
by itself at settings.MAX_RECORDING_SECONDS (counting down during the last seconds).
on_record_start / on_record_stop run in order on a single background worker thread,
so a quick start→stop can never overtake each other.
External layers (audio, STT, etc.) wire in via the callback properties:
    app.on_record_start  — called when recording begins
    app.on_record_stop   — called when recording stops; receives no args. The pipeline
                           MUST call app.set_idle() when it's done (success or error);
                           until then the record button and hotkey are disabled.
    app.on_device_change — called with the new device index when the user picks a mic
    app.on_compute_change — called with 'auto'|'cuda'|'cpu' when the user picks a compute target
    app.on_copy          — called with the transcript text when the user clicks Copiar
    app.recording_probe  — optional () -> (level 0..1, elapsed seconds), polled while
                           recording to drive the level meter, timer and max length
    app.on_ai_change     — called with "Server · model" when the user picks an AI model
    app.on_ai_action     — called when the AI row is clicked with nothing to choose
                           (search again / start a local server)
    app.on_ui_change     — called with a dict of UI preferences that changed
                           (auto_paste, compact, full_pos, compact_pos) so they can be saved
"""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from typing import Callable, Optional

import customtkinter as ctk
from PIL import Image

from config import settings
from src import i18n
from src.i18n import t
from src.ui import _screen
from src.ui._taskbar import (
    apply_taskbar_icon,
    force_taskbar_entry,
    set_app_user_model_id,
)

_ICON_PATH = Path(__file__).parent / "fluxus_icon.png"
_ICO_PATH = Path(__file__).parent / "fluxus_icon.ico"
_APP_USER_MODEL_ID = "dorvincrew.fluxus"

# ── Theme ────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ── Palette ──────────────────────────────────────────────────────────────────
_CLR_BG = "#1a1a1a"
_CLR_SURFACE = "#2b2b2b"
_CLR_IDLE = "#FF4444"
_CLR_RECORDING = "#bf3a3a"
_CLR_BUSY = "#444444"
_CLR_TEXT = "#e0e0e0"
_CLR_SUBTEXT = "#888888"
_CLR_OK = "#2e9e5b"
_CLR_WARN = "#d08a1f"
# Command mode: blue, so it can't be mistaken for dictation (red).
_CLR_COMMAND = "#3b7ddd"
_CLR_COMMAND_HOVER = "#336bc0"
_CLR_COMMAND_REC = "#2a5aa6"
# Colour-keyed to fully transparent in compact mode (must not appear anywhere else).
_CLR_TRANSPARENT = "#010203"

# Logical (unscaled) sizes; CTk multiplies them by the DPI scaling factor.
_FULL_W, _FULL_H = 300, 315
_COMPACT_W, _COMPACT_H = 64, 64
_COMPACT_CIRCLE = 52   # button diameter; the rest of the 64 px is room for the level ring
_RING_MAX_GROW = 5     # px the level ring grows outwards at full volume
# Where the record button sits inside the full view (centre, logical px) — the
# compact button appears there on first collapse, and vice versa.
_FULL_RECORD_CX, _FULL_RECORD_CY = 150, 285
_DRAG_THRESHOLD = 4  # px of movement before a press on the compact button counts as a drag
_FLASH_MS = 1500
_METER_MS = 50        # level meter / timer refresh while recording
_PUMP_MS = 15         # how often the UI thread runs work posted by other threads
_METER_DECAY = 0.8    # falls smoothly instead of flickering between audio blocks
_CLR_RING = "#ff9a9a"

_COMPUTE_LABELS = {
    "Auto": "auto",
    "GPU (CUDA)": "cuda",
    "CPU": "cpu",
}
_COMPUTE_REVERSE = {v: k for k, v in _COMPUTE_LABELS.items()}

_ERROR_RESET_MS = 4000

# Record-button states
_IDLE = "idle"
_RECORDING = "recording"
_PROCESSING = "processing"


class App(ctk.CTk):
    """FLUXUS floating widget."""

    def __init__(self) -> None:
        # Must run before the HWND is created so the taskbar groups under our identity.
        set_app_user_model_id(_APP_USER_MODEL_ID)
        super().__init__(fg_color=_CLR_BG)

        # ── Callbacks (wired by pipeline in main.py) ─────────────────────────
        self.on_record_start: Optional[Callable[[], None]] = None
        self.on_record_stop: Optional[Callable[[], None]] = None
        self.on_device_change: Optional[Callable[[int], None]] = None
        self.on_compute_change: Optional[Callable[[str], None]] = None
        self.on_copy: Optional[Callable[[str], None]] = None
        self.on_ui_change: Optional[Callable[[dict], None]] = None
        self.on_ai_change: Optional[Callable[[str], None]] = None
        self.on_ai_action: Optional[Callable[[], None]] = None
        # ☰ command menu: provider of [(section, [(label, what to say)])] + examples,
        # a runner for a chosen entry, and "edit my commands".
        self.command_menu: Optional[Callable[[], tuple[list, list[str]]]] = None
        self.on_run_command: Optional[Callable[[str], None]] = None
        self.on_edit_commands: Optional[Callable[[], None]] = None
        # "Start with Windows" checkbox in the ☰ menu: current state + setter.
        self.autostart_state: Optional[Callable[[], bool]] = None
        self.on_autostart_change: Optional[Callable[[bool], None]] = None
        # Updates: a newer release found (version, page URL), how to open a URL, and a
        # manual "check now".
        self.update_available: Optional[tuple[str, str]] = None
        self.on_open_url: Optional[Callable[[str], None]] = None
        self.on_check_updates: Optional[Callable[[], None]] = None
        self.recording_probe: Optional[Callable[[], tuple[float, float]]] = None

        # ── Internal state ────────────────────────────────────────────────────
        self._state = _IDLE
        # Push-to-talk: the press currently held ({"source", "t", "started"}) or None.
        self._hold: Optional[dict] = None
        self._hotkey_handle = None          # keyboard's handle for the global hotkey
        self.hotkey_paused = False          # True while ⚙ captures a new combination
        self.settings_values: Optional[Callable[[], dict]] = None
        self.settings_defaults: Optional[Callable[[], dict]] = None
        self.on_settings_save: Optional[Callable[[dict], Optional[str]]] = None
        # ⚙ AI page: provider, url, key → (models, error); runs off the main thread.
        self.on_ai_test: Optional[Callable[[str, str, str], tuple[list[str], str]]] = None
        self.ai_key_saved: Optional[Callable[[str], bool]] = None
        self._settings_window = None
        self._alive = True  # False once destroy() starts; late worker-thread calls become no-ops
        self._calls: "queue.SimpleQueue[Callable[[], None]]" = queue.SimpleQueue()
        self._status_seq = 0  # bumped on every status change; lets stale resets bail out
        self._drag_dx = 0
        self._drag_dy = 0
        self._dragged = False
        # Single worker → record start/stop callbacks always run in click order.
        self._worker = _SerialWorker("fluxus-pipeline")
        self._device_labels: dict[str, int] = {}
        # Why there is no mic to pick (shown in the picker); None = mics available.
        self._mic_problem: Optional[str] = t("mic.searching").strip("🎤 ▾")
        self._current_transcript: str = ""
        # Plain bools (not Tk vars) so the pipeline thread can read them safely.
        self._auto_paste = settings.AUTO_PASTE
        self._polish = settings.LLM_ENABLED
        self._polish_level = settings.POLISH_LEVEL
        # Command mode: every dictation is an order ("abre YouTube"), never pasted.
        self._command_mode = False
        self._ai_labels: list[str] = []
        # Compact mode. Positions (screen px) are tracked here, not read back via
        # winfo_x(), which is stale until Tk processes pending geometry changes.
        self._compact = False
        self._full_pos: Optional[tuple[int, int]] = None
        self._compact_pos: Optional[tuple[int, int]] = None
        self._cdrag: Optional[dict] = None
        self._flash: Optional[tuple[str, str]] = None  # (colour, symbol) while flashing
        self._flash_seq = 0
        # Recording feedback
        self._meter_gen = 0           # bumped per recording; stale meter ticks bail out
        self._meter_level = 0.0
        self._rec_started = 0.0
        self._countdown: Optional[int] = None  # seconds left, during the final warning

        # ── Load icon ────────────────────────────────────────────────────────
        self._icon_img_large = ctk.CTkImage(
            light_image=Image.open(_ICON_PATH),
            dark_image=Image.open(_ICON_PATH),
            size=(22, 22),
        )
        self._icon_img_small = ctk.CTkImage(
            light_image=Image.open(_ICON_PATH),
            dark_image=Image.open(_ICON_PATH),
            size=(16, 16),
        )

        self._build_window()
        self._build_widgets()
        self._bind_drag()
        self._bind_hotkey()
        # Work posted from other threads (see _post) is run from here, on the UI thread.
        self.after(_PUMP_MS, self._pump)

    # ── Window setup ─────────────────────────────────────────────────────────

    def _build_window(self) -> None:
        self.title("FLUXUS")
        self.geometry(f"{_FULL_W}x{_FULL_H}")
        self.resizable(False, False)
        self.overrideredirect(True)           # borderless
        self.wm_attributes("-topmost", True)  # always-on-top
        self.wm_attributes("-alpha", settings.WINDOW_OPACITY)
        # Title-bar / Alt-Tab icon (Tk-level, used inside the app window).
        if _ICON_PATH.exists():
            from PIL import ImageTk
            _raw = Image.open(_ICON_PATH).resize((32, 32))
            self._tk_icon = ImageTk.PhotoImage(_raw)
            self.iconphoto(True, self._tk_icon)
        # Windows taskbar reads from the window-class icon, which iconphoto
        # doesn't reliably set on borderless windows — point iconbitmap at a
        # real .ico so the FLUXUS logo (not the Tk default) shows up there.
        if _ICO_PATH.exists():
            try:
                self.iconbitmap(default=str(_ICO_PATH))
            except Exception as exc:
                print(f"[FLUXUS] iconbitmap failed: {exc}")
        self._center_window()
        # overrideredirect strips the window from the Windows taskbar; re-add it
        # via WS_EX_APPWINDOW so users can find/focus FLUXUS like any other app.
        force_taskbar_entry(self)
        if _ICO_PATH.exists():
            apply_taskbar_icon(self, str(_ICO_PATH))

    def _center_window(self) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        s = self._get_window_scaling()
        w, h = round(_FULL_W * s), round(_FULL_H * s)
        x = (sw - w) // 2
        y = sh - h - 80  # near taskbar by default
        self.geometry(f"{_FULL_W}x{_FULL_H}+{x}+{y}")
        self._full_pos = (x, y)

    # ── Widgets ───────────────────────────────────────────────────────────────

    def _build_widgets(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Title bar row
        title_bar = ctk.CTkFrame(self, fg_color=_CLR_SURFACE, height=28, corner_radius=0)
        title_bar.grid(row=0, column=0, sticky="ew")
        self._title_bar = title_bar
        title_bar.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            title_bar,
            text=" FLUXUS",
            image=self._icon_img_small,
            compound="left",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=_CLR_TEXT,
            anchor="w",
        )
        title_label.grid(row=0, column=0, sticky="w", padx=(6, 0), pady=4)
        # Only the title bar drags the window, so selecting transcript text doesn't.
        self._drag_handles = (title_bar, title_label)

        self._polish_switch = ctk.CTkSwitch(
            title_bar,
            text=t("ui.polish"),
            width=36,
            switch_width=26,
            switch_height=13,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color=_CLR_SUBTEXT,
            progress_color=_CLR_IDLE,
            command=self._on_polish_toggled,
        )
        if self._polish:
            self._polish_switch.select()
        self._polish_switch.grid(row=0, column=1, sticky="e", padx=(0, 6))

        self._paste_switch = ctk.CTkSwitch(
            title_bar,
            text=t("ui.paste"),
            width=36,
            switch_width=26,
            switch_height=13,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color=_CLR_SUBTEXT,
            progress_color=_CLR_IDLE,
            command=self._on_paste_toggled,
        )
        if self._auto_paste:
            self._paste_switch.select()
        self._paste_switch.grid(row=0, column=2, sticky="e", padx=(0, 4))

        self._collapse_btn = ctk.CTkButton(
            title_bar,
            text="—",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color="#3a3a3a",
            text_color=_CLR_SUBTEXT,
            font=ctk.CTkFont(size=11),
            corner_radius=0,
            command=lambda: self.set_compact(True),
        )
        self._collapse_btn.grid(row=0, column=3, sticky="e")

        self._close_btn = ctk.CTkButton(
            title_bar,
            text="✕",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color="#4a1a1a",
            text_color=_CLR_SUBTEXT,
            font=ctk.CTkFont(size=11),
            corner_radius=0,
            command=self.destroy,
        )
        self._close_btn.grid(row=0, column=4, sticky="e")

        # Body
        body = ctk.CTkFrame(self, fg_color=_CLR_BG, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(10, 12))
        body.grid_columnconfigure(0, weight=1)
        self._body = body

        self._status_label = ctk.CTkLabel(
            body,
            text=t("status.ready"),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=_CLR_SUBTEXT,
            anchor="center",
        )
        self._status_label.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        # Mic picker — collapsed by default, expands on click and re-collapses on selection.
        self._mic_frame = ctk.CTkFrame(body, fg_color="transparent", height=24)
        self._mic_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self._mic_frame.grid_columnconfigure(0, weight=1)
        self._mic_frame.grid_propagate(False)

        self._mic_btn = ctk.CTkButton(
            self._mic_frame,
            text=t("mic.searching"),
            fg_color="transparent",
            hover_color=_CLR_SURFACE,
            text_color=_CLR_SUBTEXT,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            corner_radius=4,
            command=self._expand_mic_picker,
        )
        self._mic_btn.grid(row=0, column=0, sticky="ew")

        self._mic_combo = ctk.CTkComboBox(
            self._mic_frame,
            values=[],
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            command=self._on_mic_chosen,
            state="readonly",
        )
        self._mic_combo.grid(row=0, column=0, sticky="ew")
        self._mic_combo.grid_remove()

        # Compute picker — same collapse/expand pattern as the mic picker.
        self._compute_frame = ctk.CTkFrame(body, fg_color="transparent", height=24)
        self._compute_frame.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self._compute_frame.grid_columnconfigure(0, weight=1)
        self._compute_frame.grid_propagate(False)

        self._compute_btn = ctk.CTkButton(
            self._compute_frame,
            text="🖥 Auto ▾",
            fg_color="transparent",
            hover_color=_CLR_SURFACE,
            text_color=_CLR_SUBTEXT,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            corner_radius=4,
            command=self._expand_compute_picker,
        )
        self._compute_btn.grid(row=0, column=0, sticky="ew")

        self._compute_combo = ctk.CTkComboBox(
            self._compute_frame,
            values=list(_COMPUTE_LABELS.keys()),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            command=self._on_compute_chosen,
            state="readonly",
        )
        self._compute_combo.grid(row=0, column=0, sticky="ew")
        self._compute_combo.grid_remove()

        # AI picker — server/model used for polishing; same collapse/expand pattern.
        self._ai_frame = ctk.CTkFrame(body, fg_color="transparent", height=24)
        self._ai_frame.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self._ai_frame.grid_columnconfigure(0, weight=1)
        self._ai_frame.grid_propagate(False)

        self._ai_btn = ctk.CTkButton(
            self._ai_frame,
            text="🧠 " + t("ai.searching"),
            fg_color="transparent",
            hover_color=_CLR_SURFACE,
            text_color=_CLR_SUBTEXT,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            corner_radius=4,
            command=self._expand_ai_picker,
        )
        self._ai_btn.grid(row=0, column=0, sticky="ew")

        self._ai_combo = ctk.CTkComboBox(
            self._ai_frame,
            values=[],
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            command=self._on_ai_chosen,
            state="readonly",
        )
        self._ai_combo.grid(row=0, column=0, sticky="ew")
        self._ai_combo.grid_remove()

        # Cleanup level toggle: "Suave" ↔ "A fondo".
        self._level_btn = ctk.CTkButton(
            self._ai_frame,
            text="",
            width=58,
            fg_color=_CLR_SURFACE,
            hover_color="#3a3a3a",
            text_color=_CLR_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=22,
            corner_radius=4,
            command=self._toggle_polish_level,
        )
        self._level_btn.grid(row=0, column=1, sticky="e", padx=(6, 0))
        self._render_level_btn()

        # Transcript area — textbox (selectable, read-only) + Copiar button.
        transcript_frame = ctk.CTkFrame(body, fg_color="transparent")
        transcript_frame.grid(row=4, column=0, sticky="nsew", pady=(0, 8))
        transcript_frame.grid_columnconfigure(0, weight=1)
        transcript_frame.grid_rowconfigure(0, weight=1)

        self._transcript_textbox = ctk.CTkTextbox(
            transcript_frame,
            height=70,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            fg_color=_CLR_SURFACE,
            text_color=_CLR_TEXT,
            border_width=0,
            corner_radius=6,
            wrap="word",
        )
        self._transcript_textbox.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._transcript_textbox.configure(state="disabled")

        self._copy_btn = ctk.CTkButton(
            transcript_frame,
            text=t("ui.copy"),
            width=64,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            fg_color=_CLR_SURFACE,
            hover_color="#3a3a3a",
            text_color=_CLR_SUBTEXT,
            text_color_disabled="#555",
            corner_radius=6,
            state="disabled",
            command=self._on_copy_click,
        )
        self._copy_btn.grid(row=0, column=1, sticky="ns")

        body.grid_rowconfigure(4, weight=1)

        record_row = ctk.CTkFrame(body, fg_color="transparent")
        record_row.grid(row=6, column=0, sticky="ew")
        record_row.grid_columnconfigure(2, weight=1)

        # ⚡ toggles command mode (orders instead of dictation).
        self._mode_btn = ctk.CTkButton(
            record_row,
            text="⚡",
            width=36,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI Symbol", size=15, weight="bold"),
            fg_color=_CLR_SURFACE,
            hover_color="#3a3a3a",
            text_color=_CLR_SUBTEXT,
            command=self._toggle_command_mode,
        )
        self._mode_btn.grid(row=0, column=0, sticky="w", padx=(0, 6))

        # ☰ lists every command; clicking one runs it.
        self._menu_btn = ctk.CTkButton(
            record_row,
            text="☰",
            width=36,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI Symbol", size=15, weight="bold"),
            fg_color=_CLR_SURFACE,
            hover_color="#3a3a3a",
            text_color=_CLR_SUBTEXT,
            command=self._show_command_menu,
        )
        self._menu_btn.grid(row=0, column=1, sticky="w", padx=(0, 6))

        self._record_btn = ctk.CTkButton(
            record_row,
            text=t("ui.record"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=_CLR_IDLE,
            hover_color="#cc3333",
            height=36,
            corner_radius=8,
        )
        # Press/release instead of `command`: a click toggles, holding talks.
        self._record_btn.bind("<ButtonPress-1>", lambda _e: self._press("mouse"))
        self._record_btn.bind("<ButtonRelease-1>", lambda _e: self._release("mouse"))
        self._record_btn.grid(row=0, column=2, sticky="ew")

        # Level meter: thin bar above the record button, moves only while recording.
        self._level_bar = ctk.CTkProgressBar(
            body, height=4, corner_radius=2,
            fg_color=_CLR_SURFACE, progress_color=_CLR_IDLE,
        )
        self._show_level(0)
        self._level_bar.grid(row=5, column=0, sticky="ew", pady=(0, 6))

        # Compact mode: a single round button, shown instead of title bar + body.
        # Drawn on a plain Canvas: CTkButton pads its text by the corner radius,
        # which in a fully round 56 px button leaves no room for the symbol.
        s = self._get_window_scaling()
        d = round(_COMPACT_W * s)
        self._compact_btn = tk.Canvas(
            self, width=d, height=d, bg=_CLR_TRANSPARENT,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        r = _COMPACT_CIRCLE * s / 2
        self._compact_center = d / 2
        self._compact_radius = r
        # Level ring (behind the circle), hidden unless recording with sound.
        self._compact_ring = self._compact_btn.create_oval(
            0, 0, 0, 0, outline=_CLR_RING, width=max(2, round(2 * s)), state="hidden")
        self._compact_circle = self._compact_btn.create_oval(
            d / 2 - r, d / 2 - r, d / 2 + r, d / 2 + r, outline="")
        self._compact_glyph = self._compact_btn.create_text(
            d / 2, d / 2, fill="white", font=("Segoe UI Symbol", -round(22 * s), "bold"),
        )
        self._compact_hover = False
        self._compact_btn.bind("<Enter>", lambda _e: self._set_compact_hover(True))
        self._compact_btn.bind("<Leave>", lambda _e: self._set_compact_hover(False))
        self._render_compact_btn()
        # Own press/drag/release handling: a press that moves is a drag,
        # a press that doesn't is a click.
        self._compact_btn.bind("<ButtonPress-1>", self._on_compact_press)
        self._compact_btn.bind("<B1-Motion>", self._on_compact_motion)
        self._compact_btn.bind("<ButtonRelease-1>", self._on_compact_release)
        # Right-click: small menu (switch mode, run a command, expand).
        self._compact_btn.bind("<Button-3>", self._show_compact_menu)

    # ── Drag ─────────────────────────────────────────────────────────────────

    def _bind_drag(self) -> None:
        for widget in self._drag_handles:
            widget.bind("<ButtonPress-1>", self._on_drag_start)
            widget.bind("<B1-Motion>", self._on_drag_motion)
            widget.bind("<ButtonRelease-1>", self._on_drag_end)

    # Screen coordinates (x_root/y_root) so it doesn't matter which handle got the event.
    def _on_drag_start(self, event) -> None:
        x, y = self._full_pos or (self.winfo_x(), self.winfo_y())
        self._drag_dx = event.x_root - x
        self._drag_dy = event.y_root - y
        self._dragged = False

    def _on_drag_motion(self, event) -> None:
        x = event.x_root - self._drag_dx
        y = event.y_root - self._drag_dy
        self.geometry(f"+{x}+{y}")
        self._full_pos = (x, y)
        self._dragged = True

    def _on_drag_end(self, _event) -> None:
        if self._dragged and self._full_pos:
            self._emit_ui(full_pos=list(self._full_pos))
        self._dragged = False

    # ── Hotkey ────────────────────────────────────────────────────────────────

    def _bind_hotkey(self) -> None:
        error = self.set_hotkey(settings.HOTKEY)
        if error:
            print(f"[FLUXUS] Hotkey registration failed: {error}")
        # Space works like the hotkey, but only while FLUXUS has focus (a global
        # Space would stop you typing spaces anywhere else).
        self.bind("<KeyPress-space>", lambda _e: (self._press("space"), "break")[1])
        self.bind("<KeyRelease-space>", lambda _e: (self._release("space"), "break")[1])
        # Switching window while holding Space: we'd never see the release.
        self.bind("<FocusOut>", lambda _e: self._release("space"), add="+")

    def set_hotkey(self, combo: str) -> Optional[str]:
        """Register `combo` as the global hotkey in place of the current one.
        Returns None, or why it failed (the previous hotkey then stays active)."""
        try:
            import keyboard  # type: ignore[import]
        except Exception as exc:
            return str(exc)
        try:
            handle = keyboard.add_hotkey(combo, self._hotkey_pressed)
        except Exception as exc:          # unknown key name, etc.
            return str(exc) or type(exc).__name__
        if self._hotkey_handle is not None:
            try:
                keyboard.remove_hotkey(self._hotkey_handle)
            except Exception as exc:
                print(f"[FLUXUS] removing the old hotkey failed: {exc}")
        self._hotkey_handle = handle
        return None

    def _hotkey_pressed(self) -> None:
        # keyboard callbacks fire on a background thread — schedule on main thread.
        # Key auto-repeat fires this again while held; _press() ignores repeats.
        if self.hotkey_paused:
            return
        self._post(lambda: self._press("hotkey"))

    # ── Push-to-talk ──────────────────────────────────────────────────────────

    def _press(self, source: str) -> None:
        """Record/stop press from `source` ("hotkey" | "space" | "mouse")."""
        if self._hold is not None:
            return                                  # auto-repeat while held
        if self._state == _IDLE:
            self._start_recording()
            self._hold = {"source": source, "t": time.monotonic(), "started": True}
        elif self._state == _RECORDING:
            self._stop_recording()
            self._hold = {"source": source, "t": time.monotonic(), "started": False}
        else:
            return                                  # processing: ignore
        if source == "hotkey":
            self.after(settings._HOLD_POLL_MS, self._watch_hotkey_release)

    def _release(self, source: str) -> None:
        hold, self._hold = self._hold, None
        if hold is None or hold["source"] != source:
            self._hold = hold
            return
        held = time.monotonic() - hold["t"]
        # Held long enough after starting → push-to-talk: stop on release.
        # Short press → toggle: keep recording until the next press.
        if hold["started"] and held >= settings.HOLD_SECONDS and self._state == _RECORDING:
            self._stop_recording()

    def _watch_hotkey_release(self) -> None:
        """The global hook only reports presses; poll until the hotkey is let go."""
        if not self._alive or self._hold is None or self._hold["source"] != "hotkey":
            return
        try:
            import keyboard  # type: ignore[import]
            still_down = keyboard.is_pressed(settings.HOTKEY)
        except Exception:
            still_down = False
        if still_down:
            self.after(settings._HOLD_POLL_MS, self._watch_hotkey_release)
        else:
            self._release("hotkey")

    # ── Record toggle ─────────────────────────────────────────────────────────

    def _toggle_record(self) -> None:
        if self._state == _IDLE:
            self._start_recording()
        elif self._state == _RECORDING:
            self._stop_recording()
        # _PROCESSING: ignore until the pipeline calls set_idle().

    def _start_recording(self) -> None:
        self._flash = None  # a new recording cancels any pending success/error flash
        self._set_state(_RECORDING)
        self.clear_transcript()
        self.set_status(t("status.recording"))
        self._submit(self.on_record_start)

    def _stop_recording(self) -> None:
        self._set_state(_PROCESSING)
        self.set_status(t("status.processing"))
        self._submit(self.on_record_stop)

    def _set_state(self, state: str) -> None:
        self._state = state
        self._countdown = None
        if state == _RECORDING:
            self._start_meter()
        else:
            self._reset_meter()
        cmd = self._command_mode
        if state == _IDLE:
            self._record_btn.configure(
                text=t("ui.order") if cmd else t("ui.record"),
                fg_color=_CLR_COMMAND if cmd else _CLR_IDLE,
                hover_color=_CLR_COMMAND_HOVER if cmd else "#cc3333",
                state="normal",
            )
        elif state == _RECORDING:
            self._record_btn.configure(
                text=t("ui.stop"),
                fg_color=_CLR_COMMAND_REC if cmd else _CLR_RECORDING,
                hover_color=_CLR_COMMAND_REC if cmd else "#a33030",
                state="normal",
            )
        else:
            self._record_btn.configure(
                text=t("ui.processing_btn"), fg_color=_CLR_BUSY, state="disabled"
            )
        self._render_compact_btn()

    def _submit(self, callback: Optional[Callable[[], None]]) -> None:
        if callback is None:
            if self._state == _PROCESSING:
                self._set_state(_IDLE)
            return
        self._worker.submit(lambda: self._run_callback(callback))

    def _run_callback(self, callback: Callable[[], None]) -> None:
        # Safety net: an uncaught error in the pipeline must never leave the UI stuck.
        try:
            callback()
        except Exception as exc:
            print(f"[FLUXUS] pipeline error: {exc!r}")
            self.notify_error(str(exc) or exc.__class__.__name__)
            self.set_idle()

    def set_idle(self) -> None:
        """Return the record button to idle (thread-safe). Call when processing ends
        or when a recording couldn't start."""
        self._post(lambda: self._set_state(_IDLE))

    # ── Recording feedback (level meter, timer, max length) ───────────────────

    def _start_meter(self) -> None:
        self._meter_gen += 1
        self._meter_level = 0.0
        self._rec_started = time.monotonic()
        gen = self._meter_gen
        self.after(_METER_MS, lambda: self._meter_tick(gen))

    def _reset_meter(self) -> None:
        self._meter_gen += 1          # stops any running tick loop
        self._meter_level = 0.0
        self._show_level(0)
        self._compact_btn.itemconfigure(self._compact_ring, state="hidden")

    def _probe(self) -> tuple[float, float]:
        fallback = (0.0, time.monotonic() - self._rec_started)
        if self.recording_probe is None:
            return fallback
        try:
            level, elapsed = self.recording_probe()
            return max(0.0, min(1.0, float(level))), float(elapsed)
        except Exception:
            return fallback

    def _meter_tick(self, gen: int) -> None:
        if not self._alive or gen != self._meter_gen or self._state != _RECORDING:
            return
        level, elapsed = self._probe()
        self._meter_level = max(level, self._meter_level * _METER_DECAY)
        self._render_meter()

        limit = settings.MAX_RECORDING_SECONDS
        if limit and elapsed >= limit:
            self._stop_recording()
            self.set_status(t("status.limit_reached", time=_fmt_time(limit)))
            return

        left = limit - elapsed if limit else None
        countdown = (
            max(1, int(left + 0.999))
            if left is not None and left <= settings.RECORDING_WARN_SECONDS
            else None
        )
        if countdown != self._countdown:
            self._countdown = countdown
            self._render_compact_btn()
        if countdown is not None:
            self._record_btn.configure(text=t("ui.stop_countdown", seconds=countdown), fg_color=_CLR_WARN,
                                       hover_color=_CLR_WARN)
        else:
            self._record_btn.configure(text=t("ui.stop_time", time=_fmt_time(elapsed)))
        self.after(_METER_MS, lambda: self._meter_tick(gen))

    def _show_level(self, level: float) -> None:
        # At 0, CTkProgressBar still paints a small rounded cap: hide it by
        # matching the track colour, so the bar is invisible when there's no sound.
        self._level_bar.configure(progress_color=_CLR_IDLE if level > 0.01 else _CLR_SURFACE)
        self._level_bar.set(level)

    def _render_meter(self) -> None:
        level = self._meter_level
        self._show_level(level)
        if level < 0.05:
            self._compact_btn.itemconfigure(self._compact_ring, state="hidden")
            return
        s = self._get_window_scaling()
        c = self._compact_center
        r = self._compact_radius + s + level * _RING_MAX_GROW * s
        self._compact_btn.coords(self._compact_ring, c - r, c - r, c + r, c + r)
        self._compact_btn.itemconfigure(self._compact_ring, state="normal")

    # ── Mic picker ────────────────────────────────────────────────────────────

    def set_input_devices(
        self,
        devices: list[tuple[int, str]],
        current: Optional[int] = None,
    ) -> None:
        """Populate the mic picker. `devices` is [(index, name), ...]."""
        self._mic_problem = None if devices else t("mic.none_found")
        self._mic_btn.configure(text_color=_CLR_SUBTEXT)
        self._device_labels = {}
        labels: list[str] = []
        for idx, name in devices:
            label = self._unique_label(name, labels)
            self._device_labels[label] = idx
            labels.append(label)

        self._mic_combo.configure(values=labels or [""])

        chosen_label: Optional[str] = None
        if current is not None:
            for label, idx in self._device_labels.items():
                if idx == current:
                    chosen_label = label
                    break
        if chosen_label is None and labels:
            chosen_label = labels[0]

        if chosen_label is not None:
            self._mic_combo.set(chosen_label)
            self._update_mic_btn_label(chosen_label)
        else:
            self._mic_btn.configure(text=t("mic.none"))

    @staticmethod
    def _unique_label(name: str, existing: list[str]) -> str:
        # sounddevice can list the same device name twice (different APIs); disambiguate.
        if name not in existing:
            return name
        n = 2
        while f"{name} ({n})" in existing:
            n += 1
        return f"{name} ({n})"

    def _update_mic_btn_label(self, label: str) -> None:
        short = label if len(label) <= 32 else label[:31] + "…"
        self._mic_btn.configure(text=f"🎤 {short} ▾")

    def set_mic_unavailable(self, reason: str, hint: Optional[str] = None) -> None:
        """Show, persistently in the picker, why no mic can be listed (main thread).
        Clicking the picker then shows `hint` (what to do about it) in the status."""
        self._mic_problem = hint or reason
        self._mic_btn.configure(text=f"🎤 {reason}", text_color=_CLR_WARN)

    def _expand_mic_picker(self) -> None:
        if self._mic_problem is not None:
            # Nothing to choose from: explain instead of opening an empty list.
            self.set_status(self._mic_problem)
            return
        self._mic_btn.grid_remove()
        self._mic_combo.grid()
        self._mic_combo.focus_set()

    def _on_mic_chosen(self, label: str) -> None:
        self._mic_combo.grid_remove()
        self._mic_btn.grid()
        self._update_mic_btn_label(label)
        idx = self._device_labels.get(label)
        if idx is not None and self.on_device_change:
            self.on_device_change(idx)

    # ── Compute picker ────────────────────────────────────────────────────────

    def set_compute_device(self, choice: str) -> None:
        """Programmatically reflect the active compute mode in the picker.
        choice: 'auto' | 'cuda' | 'cpu'."""
        label = _COMPUTE_REVERSE.get(choice, "Auto")
        self._post(lambda: self._render_compute(label))

    def _render_compute(self, label: str) -> None:
        self._compute_combo.set(label)
        self._compute_btn.configure(text=f"🖥 {label} ▾")

    def _expand_compute_picker(self) -> None:
        self._compute_btn.grid_remove()
        self._compute_combo.grid()
        self._compute_combo.focus_set()

    def _on_compute_chosen(self, label: str) -> None:
        self._compute_combo.grid_remove()
        self._compute_btn.grid()
        self._compute_btn.configure(text=f"🖥 {label} ▾")
        choice = _COMPUTE_LABELS.get(label, "auto")
        if self.on_compute_change:
            self.on_compute_change(choice)

    # ── AI picker ─────────────────────────────────────────────────────────────

    def set_ai_choices(self, labels: list[str], current: Optional[str]) -> None:
        """Offer these "Server · model" labels (main thread). Empty → use set_ai_message."""
        self._ai_labels = list(labels)
        self._ai_combo.configure(values=self._ai_labels or [""])
        if current:
            self._ai_combo.set(current)
            self._render_ai_btn(current)

    def set_ai_message(self, text: str, warn: bool = False) -> None:
        """No model to choose: show why / what a click will do (main thread)."""
        self._ai_labels = []
        self._ai_btn.configure(text=f"🧠 {text}", text_color=_CLR_WARN if warn else _CLR_SUBTEXT)

    def _render_ai_btn(self, label: str) -> None:
        short = label if len(label) <= 34 else label[:33] + "…"
        self._ai_btn.configure(text=f"🧠 {short} ▾", text_color=_CLR_SUBTEXT)

    def _expand_ai_picker(self) -> None:
        if not self._ai_labels:
            if self.on_ai_action:
                self.on_ai_action()
            return
        self._ai_btn.grid_remove()
        self._ai_combo.grid()
        self._ai_combo.focus_set()

    def _on_ai_chosen(self, label: str) -> None:
        self._ai_combo.grid_remove()
        self._ai_btn.grid()
        self._render_ai_btn(label)
        if self.on_ai_change:
            self.on_ai_change(label)

    # ── Polish switch ─────────────────────────────────────────────────────────

    def _on_polish_toggled(self) -> None:
        self._polish = bool(self._polish_switch.get())
        self.set_status(t("status.polish_on") if self._polish else t("status.polish_off"))
        self._emit_ui(polish=self._polish)

    def _render_level_btn(self) -> None:
        self._level_btn.configure(
            text=t("ui.level_deep") if self._polish_level == "a fondo" else t("ui.level_light"))

    def _build_command_menu(self, parent=None) -> Optional[tk.Menu]:
        """☰ menu. `parent` must be the menu it cascades from, if any (Tk requires
        cascade menus to be children of their parent menu)."""
        if self.command_menu is None:
            return None
        sections, examples = self.command_menu()
        style = self._menu_style()
        menu = tk.Menu(parent or self, **style)
        if self.update_available is not None and self.on_open_url is not None:
            version, url = self.update_available
            menu.add_command(label=t("menu.download", version=version),
                             command=lambda: self.on_open_url(url))
            menu.add_separator()
        for section, items in sections:
            sub = tk.Menu(menu, **style)
            for label, say in items:
                sub.add_command(label=label, command=lambda s=say: self._run_menu_command(s))
            menu.add_cascade(label=section, menu=sub)
        if examples:
            menu.add_separator()
            menu.add_command(label=t("menu.also_say"), state="disabled")
            for line in examples:
                menu.add_command(label=f"   {line}", state="disabled")
        if self.on_edit_commands is not None:
            menu.add_separator()
            menu.add_command(label=t("menu.edit_commands"), command=self.on_edit_commands)
        from src.version import __version__

        menu.add_separator()
        if self.settings_values is not None:
            menu.add_command(label=t("menu.settings"), command=self.open_settings)
        if self.autostart_state is not None:
            var = tk.BooleanVar(menu, value=bool(self.autostart_state()))
            menu._autostart_var = var          # keep it alive while the menu exists
            menu.add_checkbutton(label=t("menu.autostart"), variable=var,
                                 onvalue=True, offvalue=False,
                                 command=lambda: self._toggle_autostart(var.get()))
        languages = tk.Menu(menu, tearoff=0)   # a cascade must be a child of its menu
        lang_var = tk.StringVar(menu, value=i18n.get_language())
        menu._language_var = lang_var
        for code, name in i18n.LANGUAGES.items():
            languages.add_radiobutton(label=name, value=code, variable=lang_var,
                                      command=lambda c=code: self.set_language(c, notify=True))
        menu.add_cascade(label=t("menu.language"), menu=languages)
        if self.on_check_updates is not None:
            menu.add_command(label=t("menu.check_updates"), command=self.on_check_updates)
        menu.add_command(label=f"FLUXUS v{__version__}", state="disabled")
        return menu

    def open_settings(self) -> None:
        """☰ → ⚙ Settings…: one window at a time (main thread)."""
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.lift()
            self._settings_window.focus_force()
            return
        from src.ui.settings_window import SettingsWindow

        self._settings_window = SettingsWindow(self, self.settings_values())

    def set_language(self, code: str, notify: bool = False) -> None:
        """Switch the UI language live (main thread); Whisper and the AI follow it."""
        if code not in i18n.LANGUAGES:
            return
        i18n.set_language(code)
        settings.apply_language(code)
        self._retranslate()
        if notify:
            self.set_status(t("status.language"))
            self._emit_ui(ui_language=code)

    def _retranslate(self) -> None:
        """Re-apply every fixed label in the current language."""
        self._polish_switch.configure(text=t("ui.polish"))
        self._paste_switch.configure(text=t("ui.paste"))
        self._copy_btn.configure(text=t("ui.copy"))
        self._render_level_btn()
        if self._state != _RECORDING:      # recording shows the running timer
            self._set_state(self._state)

    def set_update_available(self, version: str, url: str) -> None:
        """A newer release exists: say so and offer it at the top of ☰ (main thread)."""
        self.update_available = (version, url)
        self.set_status(t("status.update_available", version=version))

    def _toggle_autostart(self, on: bool) -> None:
        if self.on_autostart_change is None:
            return
        try:
            self.on_autostart_change(on)
        except OSError as exc:
            self.notify_error(t("err.autostart", error=exc))
            return
        self.set_status(t("status.autostart_on") if on else t("status.autostart_off"))

    def _menu_style(self) -> dict:
        return dict(tearoff=0, bg=_CLR_SURFACE, fg=_CLR_TEXT, activebackground=_CLR_COMMAND,
                    activeforeground="white", disabledforeground=_CLR_SUBTEXT,
                    font=("Segoe UI", 10), borderwidth=0)

    def _build_compact_menu(self) -> tk.Menu:
        """Right-click menu of the compact button."""
        menu = tk.Menu(self, **self._menu_style())
        if self._command_mode:
            menu.add_command(label=t("menu.to_dictation"), command=self._toggle_command_mode)
        else:
            menu.add_command(label=t("menu.to_command"), command=self._toggle_command_mode)
        commands = self._build_command_menu(parent=menu)
        if commands is not None:
            menu.add_cascade(label=t("menu.commands"), menu=commands)
        menu.add_separator()
        menu.add_command(label=t("menu.expand"), command=lambda: self.set_compact(False))
        return menu

    def _show_compact_menu(self, event=None) -> None:
        menu = self._build_compact_menu()
        self._compact_menu_widget = menu   # keep a reference while it's shown
        x = event.x_root if event is not None else self.winfo_rootx()
        y = event.y_root if event is not None else self.winfo_rooty()
        menu.tk_popup(x, y)

    def _show_command_menu(self) -> None:
        menu = self._build_command_menu()
        if menu is None:
            return
        self._command_menu_widget = menu   # keep a reference while it's shown
        x = self._menu_btn.winfo_rootx()
        y = self._menu_btn.winfo_rooty()
        menu.tk_popup(x, y - 4)

    def _run_menu_command(self, say: str) -> None:
        if self.on_run_command is not None:
            self._worker.submit(lambda: self._run_callback(lambda: self.on_run_command(say)))

    def _toggle_command_mode(self) -> None:
        self.set_command_mode(not self._command_mode, notify=True)
        self.set_status(
            t("status.command_mode_on") if self._command_mode
            else t("status.command_mode_off"))

    def set_command_mode(self, on: bool, notify: bool = False) -> None:
        self._command_mode = bool(on)
        self._mode_btn.configure(
            fg_color=_CLR_COMMAND if on else _CLR_SURFACE,
            hover_color=_CLR_COMMAND_HOVER if on else "#3a3a3a",
            text_color="white" if on else _CLR_SUBTEXT,
        )
        self._set_state(self._state)          # recolour record / compact buttons
        if notify:
            self._emit_ui(command_mode=self._command_mode)

    @property
    def command_mode(self) -> bool:
        """Every dictation is an order, never pasted (thread-safe)."""
        return self._command_mode

    def _toggle_polish_level(self) -> None:
        self._polish_level = "suave" if self._polish_level == "a fondo" else "a fondo"
        self._render_level_btn()
        self.set_status(
            t("status.level_deep") if self._polish_level == "a fondo"
            else t("status.level_light"))
        self._emit_ui(polish_level=self._polish_level)

    @property
    def polish_level(self) -> str:
        """"suave" | "a fondo" (thread-safe)."""
        return self._polish_level

    @property
    def polish(self) -> bool:
        """Whether AI polishing is on (thread-safe). Basic cleanup always runs."""
        return self._polish

    # ── Auto-paste switch ─────────────────────────────────────────────────────

    def _on_paste_toggled(self) -> None:
        self._auto_paste = bool(self._paste_switch.get())
        self.set_status(t("status.paste_on") if self._auto_paste else t("status.paste_off"))
        self._emit_ui(auto_paste=self._auto_paste)

    @property
    def auto_paste(self) -> bool:
        """Whether the transcript should be pasted into the previous window (thread-safe)."""
        return self._auto_paste

    # ── Compact mode ──────────────────────────────────────────────────────────

    @property
    def compact(self) -> bool:
        return self._compact

    def set_compact(self, compact: bool, notify: bool = True) -> None:
        """Switch between the full view and the single-button compact view."""
        if compact == self._compact:
            return
        s = self._get_window_scaling()
        if compact:
            x, y = self._full_pos or (self.winfo_x(), self.winfo_y())
            if self._compact_pos is None:
                # First collapse: put the button where the record button was.
                self._compact_pos = (
                    x + round((_FULL_RECORD_CX - _COMPACT_W / 2) * s),
                    y + round((_FULL_RECORD_CY - _COMPACT_H / 2) * s),
                )
            self._title_bar.grid_remove()
            self._body.grid_remove()
            self.configure(fg_color=_CLR_TRANSPARENT)
            self.wm_attributes("-transparentcolor", _CLR_TRANSPARENT)
            self._compact_btn.grid(row=0, column=0, rowspan=2)
            self._compact = True
            self._render_compact_btn()
            self._place(_COMPACT_W, _COMPACT_H, self._compact_pos)
        else:
            x, y = self._compact_pos or (self.winfo_x(), self.winfo_y())
            if self._full_pos is None:
                self._full_pos = (
                    x - round((_FULL_RECORD_CX - _COMPACT_W / 2) * s),
                    y - round((_FULL_RECORD_CY - _COMPACT_H / 2) * s),
                )
            self._compact_btn.grid_remove()
            self.wm_attributes("-transparentcolor", "")
            self.configure(fg_color=_CLR_BG)
            self._title_bar.grid()
            self._body.grid()
            self._compact = False
            self._place(_FULL_W, _FULL_H, self._full_pos)
        if notify:
            self._emit_ui(
                compact=self._compact,
                full_pos=list(self._full_pos) if self._full_pos else None,
                compact_pos=list(self._compact_pos) if self._compact_pos else None,
            )

    def _place(self, w: int, h: int, pos: Optional[tuple[int, int]]) -> None:
        """Resize to w×h (logical) at `pos`, kept inside the nearest monitor's work area."""
        s = self._get_window_scaling()
        pw, ph = round(w * s), round(h * s)
        if pos is None:
            pos = (self._compact_pos if self._compact else self._full_pos) or (
                self.winfo_x(), self.winfo_y())
        area = _screen.work_area(pos[0], pos[1], pw, ph, fallback=(
            0, 0, self.winfo_screenwidth(), self.winfo_screenheight()))
        x, y = _screen.clamp(pos[0], pos[1], pw, ph, area)
        self.geometry(f"{w}x{h}+{x}+{y}")
        if self._compact:
            self._compact_pos = (x, y)
        else:
            self._full_pos = (x, y)

    def _on_compact_press(self, event) -> None:
        wx, wy = self._compact_pos or (self.winfo_x(), self.winfo_y())
        self._cdrag = {"x": event.x_root, "y": event.y_root, "wx": wx, "wy": wy, "moved": False}

    def _on_compact_motion(self, event) -> None:
        d = self._cdrag
        if d is None:
            return
        dx, dy = event.x_root - d["x"], event.y_root - d["y"]
        if not d["moved"] and max(abs(dx), abs(dy)) < _DRAG_THRESHOLD:
            return
        d["moved"] = True
        self._compact_pos = (d["wx"] + dx, d["wy"] + dy)
        self.geometry(f"+{self._compact_pos[0]}+{self._compact_pos[1]}")

    def _on_compact_release(self, _event) -> None:
        d, self._cdrag = self._cdrag, None
        if d is None:
            return
        if d["moved"] and self._compact_pos:
            self._emit_ui(compact_pos=list(self._compact_pos))
        else:
            self._toggle_record()

    def _compact_look(self) -> tuple[str, str, str]:
        """(colour, hover colour, symbol) for the compact button's current state."""
        if self._flash is not None:
            color, symbol = self._flash
            return color, color, symbol
        if self._state == _RECORDING:
            if self._countdown is not None:
                return _CLR_WARN, _CLR_WARN, str(self._countdown)
            if self._command_mode:
                return _CLR_COMMAND_REC, _CLR_COMMAND_REC, "■"
            return _CLR_RECORDING, "#a33030", "■"
        if self._state == _PROCESSING:
            return _CLR_BUSY, _CLR_BUSY, "•••"
        if self._command_mode:
            return _CLR_COMMAND, _CLR_COMMAND_HOVER, "⚡"
        return _CLR_IDLE, "#cc3333", "●"

    def _render_compact_btn(self) -> None:
        color, hover, symbol = self._compact_look()
        self._compact_btn.itemconfigure(
            self._compact_circle, fill=hover if self._compact_hover else color
        )
        self._compact_btn.itemconfigure(self._compact_glyph, text=symbol)

    def _set_compact_hover(self, hover: bool) -> None:
        self._compact_hover = hover
        self._render_compact_btn()

    def _flash_compact(self, color: str, symbol: str) -> None:
        """Briefly show success/error on the compact button (main thread)."""
        self._flash = (color, symbol)
        self._flash_seq += 1
        seq = self._flash_seq
        self._render_compact_btn()

        def end() -> None:
            if self._flash_seq == seq:
                self._flash = None
                self._render_compact_btn()

        self.after(_FLASH_MS, end)

    # ── UI preferences ────────────────────────────────────────────────────────

    def apply_ui_prefs(
        self,
        auto_paste: Optional[bool] = None,
        compact: Optional[bool] = None,
        polish: Optional[bool] = None,
        polish_level: Optional[str] = None,
        command_mode: Optional[bool] = None,
        full_pos: Optional[list[int]] = None,
        compact_pos: Optional[list[int]] = None,
    ) -> None:
        """Restore saved UI preferences (call before run()). Doesn't emit on_ui_change."""
        if auto_paste is not None:
            self._auto_paste = auto_paste
            if auto_paste:
                self._paste_switch.select()
            else:
                self._paste_switch.deselect()
        if command_mode is not None:
            self.set_command_mode(command_mode)
        if polish_level in ("suave", "a fondo"):
            self._polish_level = polish_level
            self._render_level_btn()
        if polish is not None:
            self._polish = polish
            if polish:
                self._polish_switch.select()
            else:
                self._polish_switch.deselect()
        if compact_pos:
            self._compact_pos = (compact_pos[0], compact_pos[1])
        if full_pos:
            self._place(_FULL_W, _FULL_H, (full_pos[0], full_pos[1]))
        if compact:
            self.set_compact(True, notify=False)

    def _emit_ui(self, **changes) -> None:
        changes = {k: v for k, v in changes.items() if v is not None}
        if changes and self.on_ui_change:
            try:
                self.on_ui_change(changes)
            except Exception as exc:
                print(f"[FLUXUS] saving UI prefs failed: {exc}")

    # ── Public API ────────────────────────────────────────────────────────────

    def call_soon(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the UI thread (thread-safe; ignored once the window is closed)."""
        self._post(fn)

    def _post(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the Tk main thread, in order. Safe from any thread, including
        after the window was closed (e.g. the model warm-up finishing late).

        Other threads never call into Tk themselves: they only enqueue, and the UI
        thread runs the queue every _PUMP_MS. Calling after() from a worker thread
        raced with destroy() — a callback scheduled while the window was closing
        survived the timer cleanup and fired on a dead interpreter."""
        if self._alive:
            self._calls.put(fn)

    def _pump(self) -> None:
        if not self._alive:
            return
        while True:
            try:
                fn = self._calls.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                import traceback

                traceback.print_exc()
            if not self._alive:  # fn closed the window
                return
        self.after(_PUMP_MS, self._pump)

    def set_status(self, text: str) -> None:
        """Update the status label (thread-safe)."""
        self._post(lambda: self._apply_status(text))

    def _apply_status(self, text: str) -> int:
        self._status_seq += 1
        self._status_label.configure(text=text)
        return self._status_seq

    def show_transcript(self, text: str) -> None:
        """Display the transcript in the textbox and enable Copiar (thread-safe)."""
        self._post(lambda: self._render_transcript(text))

    def clear_transcript(self) -> None:
        """Clear the transcript textbox and disable Copiar (thread-safe)."""
        self._post(lambda: self._render_transcript(""))

    def _render_transcript(self, text: str) -> None:
        self._current_transcript = text
        self._transcript_textbox.configure(state="normal")
        self._transcript_textbox.delete("1.0", "end")
        if text:
            self._transcript_textbox.insert("1.0", text)
        self._transcript_textbox.configure(state="disabled")
        self._copy_btn.configure(state="normal" if text else "disabled")

    def _on_copy_click(self) -> None:
        text = self._current_transcript
        if not text:
            return
        if self.on_copy:
            self.on_copy(text)
        self.set_status(t("status.copied"))

    def notify_done(self, text: str) -> None:
        """Called by the pipeline when transcription is ready."""
        self.show_transcript(text)
        self.set_status(t("status.done"))
        self._post(lambda: self._flash_compact(_CLR_OK, "✓"))

    def notify_command(self, text: str, message: str, ok: bool) -> None:
        """A voice command ran (or couldn't): show what was heard and what happened."""
        self.show_transcript(text)
        if not ok:
            self.notify_error(message)
            return
        self._post(lambda: (self._apply_status(message), self._flash_compact(_CLR_OK, "⚡")))

    def notify_error(self, message: str) -> None:
        """Called by the pipeline on any error."""
        self._post(lambda: self._show_error(message))

    def _show_error(self, message: str) -> None:
        seq = self._apply_status(f"✗ {message}")
        self._flash_compact(_CLR_WARN, "!")

        def reset() -> None:
            # Only clear our own error, and only while idle — never overwrite
            # "Grabando…" or a newer message that arrived in the meantime.
            if self._status_seq == seq and self._state == _IDLE:
                self._apply_status(t("status.ready"))

        self.after(_ERROR_RESET_MS, reset)

    def destroy(self) -> None:
        if not self._alive:
            return  # already closed
        self._alive = False
        try:
            import keyboard  # type: ignore[import]
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        self._worker.shutdown()
        # Cancel pending after() callbacks (ours and CustomTkinter's) so they don't
        # fire against destroyed widgets and print "invalid command name" errors.
        # Cancel at the Tcl level only: tkinter's after_cancel() also deletes the
        # Python command, and destroy() below then fails deleting it again —
        # leaving the window alive and mainloop() hanging.
        try:
            for after_id in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", after_id)
        except Exception:
            pass
        super().destroy()

    def run(self) -> None:
        """Start the Tkinter main loop."""
        self.mainloop()


def _fmt_time(seconds: float) -> str:
    """0:07, 1:52 …"""
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}"


class _SerialWorker:
    """Runs submitted jobs one at a time, in order, on a single *daemon* thread.

    Replaces ThreadPoolExecutor, whose worker threads are non-daemon and joined at
    interpreter exit: a job stuck in native code (e.g. PortAudio waiting on a dead
    Windows Audio service) then kept the process alive after the window closed.
    """

    def __init__(self, name: str) -> None:
        self._jobs: "queue.Queue[Optional[Callable[[], None]]]" = queue.Queue()
        self._closed = False
        self._thread = threading.Thread(target=self._loop, name=name, daemon=True)
        self._thread.start()

    def submit(self, job: Callable[[], None]) -> None:
        if not self._closed:
            self._jobs.put(job)

    def shutdown(self) -> None:
        """Drop pending jobs and stop after the current one (never blocks)."""
        self._closed = True
        try:
            while True:
                self._jobs.get_nowait()
        except queue.Empty:
            pass
        self._jobs.put(None)

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            job()
