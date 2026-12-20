"""
⚙ Settings window (☰ → Ajustes… / Settings…): what used to need the .env file.

It only edits values; App.on_settings_save (main.save_settings) checks, applies and
saves them, and returns an error to show here if something can't be used (e.g. a
hotkey the keyboard library rejects). Nothing changes until Save.

The AI page picks where polishing runs (local server or a cloud API). The API key is
handed to on_settings_save once and never read back into the window: main stores it
encrypted (src/secret_store.py).

The new hotkey is captured from this window's own key events (Tk), never from a
global hook, while the current global hotkey is paused so pressing it here doesn't
start a recording.
"""

from __future__ import annotations

import re
import threading
import urllib.parse
import webbrowser
from typing import TYPE_CHECKING, Any, Optional

import customtkinter as ctk

from src import user_settings
from src.i18n import t
from src.llm import providers

if TYPE_CHECKING:
    from src.ui.app import App

_BG = "#1a1a1a"
_SURFACE = "#2b2b2b"
_TEXT = "#e0e0e0"
_SUBTEXT = "#888888"
_ERROR = "#ff6b6b"
_ACCENT = "#FF4444"

_MODIFIER_KEYSYMS = {"Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
                     "Win_L", "Win_R", "Meta_L", "Meta_R", "Super_L", "Super_R",
                     "Caps_Lock", "Num_Lock"}
# Tk keysym → the name the `keyboard` library uses.
_KEY_NAMES = {"space": "space", "Return": "enter", "Tab": "tab", "BackSpace": "backspace",
              "Insert": "insert", "Delete": "delete", "Home": "home", "End": "end",
              "Prior": "page up", "Next": "page down", "Up": "up", "Down": "down",
              "Left": "left", "Right": "right", "Pause": "pause", "Scroll_Lock": "scroll lock"}
# event.state bits on Windows.
_SHIFT, _CTRL, _ALT = 0x1, 0x4, 0x20000


def combo_from_event(keysym: str, keycode: int, state: int) -> Optional[str]:
    """"ctrl+shift+space" from a Tk key event, or None for a lone modifier."""
    if keysym in _MODIFIER_KEYSYMS:
        return None
    if 0x41 <= keycode <= 0x5A:                 # letters (whatever Shift does to keysym)
        key = chr(keycode).lower()
    elif 0x30 <= keycode <= 0x39:               # top-row digits
        key = chr(keycode)
    elif 0x70 <= keycode <= 0x87:               # F1–F24
        key = f"f{keycode - 0x6F}"
    else:
        key = _KEY_NAMES.get(keysym, keysym.lower())
    mods = [name for bit, name in ((_CTRL, "ctrl"), (_ALT, "alt"), (_SHIFT, "shift"))
            if state & bit]
    return "+".join(mods + [key])


def needs_modifier(combo: str) -> bool:
    """A bare key as a global hotkey would steal it from every app (F-keys are fine)."""
    parts = combo.split("+")
    return len(parts) == 1 and not re.fullmatch(r"f\d{1,2}", parts[0])


def _max_recording_label(seconds: int) -> str:
    if seconds == 0:
        return t("settings.no_limit")
    if seconds % 60 == 0:
        return t("settings.minutes", value=seconds // 60)
    return t("settings.seconds", value=seconds)


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, app: "App", values: dict[str, Any]) -> None:
        super().__init__(app)
        self._app = app
        self._values = dict(values)
        self._capturing = False
        self.title(t("settings.title"))
        # Our logo, not CustomTkinter's: CTkToplevel only sets its own icon (200 ms
        # later) when the window hasn't set one.
        from src.ui.app import _ICO_PATH

        if _ICO_PATH.exists():
            try:
                self.iconbitmap(str(_ICO_PATH))
            except Exception as exc:
                print(f"[FLUXUS] settings icon failed: {exc}")
        self.configure(fg_color=_BG)
        self.resizable(False, False)
        self.attributes("-topmost", True)       # FLUXUS itself is always on top
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: None if self._capturing else self.close())
        self.grid_columnconfigure(1, weight=1)

        font = ctk.CTkFont(family="Segoe UI", size=12)
        small = ctk.CTkFont(family="Segoe UI", size=10)
        self._rows: dict = {}

        # Two pages, General / AI, swapped by the segmented button.
        self._pages = {"general": ctk.CTkFrame(self, fg_color="transparent"),
                       "ai": ctk.CTkFrame(self, fg_color="transparent")}
        for page in self._pages.values():
            page.grid_columnconfigure(1, weight=1)
        self._page_labels = {t("settings.tab_general"): "general", t("settings.ai_section"): "ai"}
        self._tabs = ctk.CTkSegmentedButton(
            self, values=list(self._page_labels), font=font, command=self._show_page,
            selected_color=_ACCENT, selected_hover_color="#cc3333")
        self._tabs.grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(14, 0))
        general, ai = self._pages["general"], self._pages["ai"]

        # Hotkey
        hotkey_box = ctk.CTkFrame(general, fg_color="transparent")
        self._hotkey_label = ctk.CTkLabel(hotkey_box, text="", font=ctk.CTkFont(
            family="Segoe UI", size=12, weight="bold"), text_color=_TEXT)
        self._hotkey_label.pack(side="left")
        self._hotkey_btn = ctk.CTkButton(hotkey_box, text=t("settings.hotkey_change"), width=80,
                                         height=26, font=font, fg_color=_SURFACE,
                                         hover_color="#3a3a3a", command=self._start_capture)
        self._hotkey_btn.pack(side="left", padx=(10, 0))
        self._add_row(general, t("settings.hotkey"), hotkey_box, font)

        # Hold to talk
        hold_box = ctk.CTkFrame(general, fg_color="transparent")
        lo, hi = user_settings.HOLD_RANGE
        self._hold = ctk.CTkSlider(hold_box, from_=lo, to=hi, number_of_steps=round((hi - lo) / 0.1),
                                   width=170, button_color=_ACCENT, progress_color=_ACCENT,
                                   command=lambda _v: self._render_hold())
        self._hold.pack(side="left")
        self._hold_label = ctk.CTkLabel(hold_box, text="", width=44, font=font, text_color=_TEXT)
        self._hold_label.pack(side="left", padx=(8, 0))
        self._add_row(general, t("settings.hold_seconds"), hold_box, font,
                      hint=t("settings.hold_hint"))

        # Max recording
        self._max_choices: list[int] = list(user_settings.MAX_RECORDING_CHOICES)
        self._max = ctk.CTkOptionMenu(general, values=[], width=170, font=font,
                                      fg_color=_SURFACE, button_color=_SURFACE)
        self._add_row(general, t("settings.max_recording_seconds"), self._max, font)

        # Dictation language
        self._lang_choices = list(user_settings.DICTATION_LANGUAGES)
        self._lang_labels = [t("settings.lang_follow"), "Español", "English", t("settings.lang_auto")]
        self._lang = ctk.CTkOptionMenu(general, values=self._lang_labels, width=170, font=font,
                                       fg_color=_SURFACE, button_color=_SURFACE)
        self._add_row(general, t("settings.dictation_language"), self._lang, font)

        # Whisper model
        self._model_choices = list(user_settings.WHISPER_MODELS)
        self._model_labels = [t("settings.model_auto")] + self._model_choices[1:]
        self._model = ctk.CTkOptionMenu(general, values=self._model_labels, width=170, font=font,
                                        fg_color=_SURFACE, button_color=_SURFACE)
        self._add_row(general, t("settings.whisper_model"), self._model, font,
                      hint=t("settings.model_hint"))

        # Vocabulary
        self._hotwords = ctk.CTkEntry(general, width=260, font=font, fg_color=_SURFACE,
                                      border_width=0, placeholder_text="FLUXUS, Kubernetes…")
        self._add_row(general, t("settings.hotwords"), self._hotwords, font,
                      hint=t("settings.hotwords_hint"))

        # ── AI page ──
        self._provider_choices = list(user_settings.AI_PROVIDERS)
        self._provider_labels = [t(f"settings.provider_{p}") for p in self._provider_choices]
        self._provider = ctk.CTkOptionMenu(ai, values=self._provider_labels, width=230, font=font,
                                           fg_color=_SURFACE, button_color=_SURFACE,
                                           command=lambda _v: self._render_provider())
        self._add_row(ai, t("settings.ai_provider"), self._provider, font)

        self._base_url = ctk.CTkEntry(ai, width=260, font=font, fg_color=_SURFACE, border_width=0,
                                      placeholder_text="https://openrouter.ai/api/v1")
        self._url_row = self._add_row(ai, t("settings.ai_base_url"), self._base_url, font)

        key_box = ctk.CTkFrame(ai, fg_color="transparent")
        self._api_key = ctk.CTkEntry(key_box, width=200, font=font, fg_color=_SURFACE,
                                     border_width=0, show="•")
        self._api_key.pack(side="left")
        self._key_forget_btn = ctk.CTkButton(key_box, text=t("settings.ai_key_forget"), width=60,
                                             height=26, font=small, fg_color="transparent",
                                             hover_color="#2b2b2b", text_color=_SUBTEXT,
                                             command=self._forget_key)
        self._key_get_btn = ctk.CTkButton(key_box, text=t("settings.ai_key_get"), width=80,
                                          height=26, font=small, fg_color="transparent",
                                          hover_color="#2b2b2b", text_color="#6ea8fe",
                                          command=self._open_keys_page)
        self._key_get_btn.pack(side="left", padx=(6, 0))
        self._key_row = self._add_row(ai, t("settings.ai_api_key"), key_box, font, hint=" ")
        self._key_hint = self._key_row[-1]

        model_box = ctk.CTkFrame(ai, fg_color="transparent")
        self._ai_model = ctk.CTkComboBox(model_box, values=[""], width=200, font=font,
                                         fg_color=_SURFACE, border_width=0,
                                         button_color=_SURFACE, dropdown_font=font)
        self._ai_model.pack(side="left")
        self._test_btn = ctk.CTkButton(model_box, text=t("settings.ai_test"), width=60, height=26,
                                       font=font, fg_color=_SURFACE, hover_color="#3a3a3a",
                                       command=self._test_ai)
        self._test_btn.pack(side="left", padx=(8, 0))
        self._model_row = self._add_row(ai, t("settings.ai_model"), model_box, font, hint=" ")
        self._test_label = self._model_row[-1]

        # AI time limit
        timeout_box = ctk.CTkFrame(ai, fg_color="transparent")
        lo, hi = user_settings.TIMEOUT_RANGE
        self._timeout = ctk.CTkSlider(timeout_box, from_=lo, to=hi, number_of_steps=int(hi - lo),
                                      width=170, button_color=_ACCENT, progress_color=_ACCENT,
                                      command=lambda _v: self._render_timeout())
        self._timeout.pack(side="left")
        self._timeout_label = ctk.CTkLabel(timeout_box, text="", width=44, font=font, text_color=_TEXT)
        self._timeout_label.pack(side="left", padx=(8, 0))
        self._add_row(ai, t("settings.llm_timeout_seconds"), timeout_box, font)

        self._privacy = ctk.CTkLabel(ai, text="", font=small, text_color=_SUBTEXT,
                                     wraplength=420, justify="left", anchor="w")
        self._privacy.grid(row=self._next_row(ai), column=0, columnspan=2, sticky="w",
                           padx=16, pady=(10, 0))
        self._forget_key_on_save = False

        # Error + buttons
        self._error = ctk.CTkLabel(self, text="", font=small, text_color=_ERROR, wraplength=420)
        self._error.grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=(6, 0))
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(8, 14))
        ctk.CTkButton(buttons, text=t("settings.defaults"), width=120, height=28, font=font,
                      fg_color="transparent", border_width=1, border_color="#444444",
                      hover_color="#2b2b2b", command=self._load_defaults).pack(side="left")
        self._save_btn = ctk.CTkButton(buttons, text=t("settings.save"), width=90, height=28,
                                       font=font, fg_color=_ACCENT, hover_color="#cc3333",
                                       command=self.save)
        self._save_btn.pack(side="right")
        ctk.CTkButton(buttons, text=t("settings.cancel"), width=90, height=28, font=font,
                      fg_color=_SURFACE, hover_color="#3a3a3a",
                      command=self.close).pack(side="right", padx=(0, 8))

        self._show(self._values)
        self._tabs.set(t("settings.tab_general"))
        self._show_page(t("settings.tab_general"))
        self._place_near_app()
        self.after(50, self.focus_force)

    # ── Layout helpers ────────────────────────────────────────────────────────

    def _next_row(self, parent) -> int:
        row = self._rows.get(parent, 0)
        self._rows[parent] = row + 1
        return row

    def _add_row(self, parent, label: str, widget, font, hint: str = "") -> list:
        """Label + widget (+ hint under it) on `parent`; returns them (to hide/show)."""
        row = self._next_row(parent)
        top = 12 if row == 0 else 8
        name = ctk.CTkLabel(parent, text=label, font=font, text_color=_TEXT, anchor="w")
        name.grid(row=row, column=0, sticky="nw", padx=(16, 12), pady=(top + 3, 0))
        widget.grid(row=row, column=1, sticky="w", padx=(0, 16), pady=(top, 0))
        widgets = [name, widget]
        if hint:
            note = ctk.CTkLabel(parent, text=hint, font=ctk.CTkFont(family="Segoe UI", size=10),
                                text_color=_SUBTEXT, anchor="w")
            note.grid(row=self._next_row(parent), column=1, sticky="w", padx=(0, 16))
            widgets.append(note)
        return widgets

    def _show_page(self, label: str) -> None:
        shown = self._page_labels[label]
        for key, page in self._pages.items():
            if key == shown:
                page.grid(row=1, column=0, columnspan=2, sticky="nsew")
            else:
                page.grid_remove()

    def _place_near_app(self) -> None:
        self.update_idletasks()
        x, y = self._app.winfo_rootx(), self._app.winfo_rooty()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        left = x - w - 12                               # beside FLUXUS, left if it fits
        x = left if left >= 0 else min(x + self._app.winfo_width() + 12, sw - w)
        y = min(max(0, y), sh - h - 40)
        self.geometry(f"+{x}+{y}")

    # ── Values ↔ widgets ──────────────────────────────────────────────────────

    def _show(self, values: dict[str, Any]) -> None:
        self._hotkey = values["hotkey"]
        self._hotkey_label.configure(text=self._hotkey)
        self._hold.set(values["hold_seconds"])
        self._render_hold()
        seconds = values["max_recording_seconds"]
        if seconds not in self._max_choices:            # e.g. 90 from .env
            self._max_choices.insert(-1, seconds)
        self._max.configure(values=[_max_recording_label(s) for s in self._max_choices])
        self._max.set(_max_recording_label(seconds))
        self._lang.set(self._lang_labels[self._lang_choices.index(values["dictation_language"])])
        self._model.set(self._model_labels[self._model_choices.index(values["whisper_model"])])
        self._hotwords.delete(0, "end")
        if values["hotwords"]:
            self._hotwords.insert(0, values["hotwords"])
        self._timeout.set(values["llm_timeout_seconds"])
        self._render_timeout()
        self._provider.set(self._provider_labels[self._provider_choices.index(values["ai_provider"])])
        self._base_url.delete(0, "end")
        if values["ai_base_url"]:
            self._base_url.insert(0, values["ai_base_url"])
        self._ai_model.set(values["ai_model"] or "")
        self._ai_model.configure(values=[""])
        self._api_key.delete(0, "end")
        self._forget_key_on_save = False
        self._render_provider()

    def values(self) -> dict[str, Any]:
        """What the widgets show now."""
        max_labels = [_max_recording_label(s) for s in self._max_choices]
        return {
            "hotkey": self._hotkey,
            "hold_seconds": round(float(self._hold.get()), 1),
            "max_recording_seconds": self._max_choices[max_labels.index(self._max.get())],
            "dictation_language": self._lang_choices[self._lang_labels.index(self._lang.get())],
            "whisper_model": self._model_choices[self._model_labels.index(self._model.get())],
            "hotwords": self._hotwords.get().strip(),
            "llm_timeout_seconds": float(round(self._timeout.get())),
            "ai_provider": self.provider(),
            "ai_base_url": self._base_url.get().strip().rstrip("/"),
            "ai_model": self._ai_model.get().strip(),
        }

    def secrets(self) -> dict[str, Any]:
        """The API key typed now ("" = keep the saved one), never shown back."""
        return {"ai_api_key": self._api_key.get().strip(),
                "ai_api_key_forget": self._forget_key_on_save}

    def provider(self) -> str:
        return self._provider_choices[self._provider_labels.index(self._provider.get())]

    # ── AI page ───────────────────────────────────────────────────────────────

    def _render_provider(self) -> None:
        """Show only the rows the chosen provider needs."""
        provider = self.provider()
        cloud = provider != "local"
        for widgets, shown in ((self._url_row, provider == "custom"),
                               (self._key_row, cloud), (self._model_row, cloud)):
            for w in widgets:
                if shown:
                    w.grid()
                else:
                    w.grid_remove()
        p = providers.PROVIDERS.get(provider)
        if p and p.keys_url:
            self._key_get_btn.pack(side="left", padx=(6, 0))
        else:
            self._key_get_btn.pack_forget()
        saved = bool(self._app.ai_key_saved and self._app.ai_key_saved(provider))
        if saved and not self._forget_key_on_save:
            self._key_forget_btn.pack(side="left", padx=(6, 0))
            self._key_hint.configure(text=t("settings.ai_key_saved"))
        else:
            self._key_forget_btn.pack_forget()
            self._key_hint.configure(text=t("settings.ai_key_forgotten")
                                     if self._forget_key_on_save else t("settings.ai_key_new"))
        self._test_label.configure(text=t("settings.ai_model_hint"), text_color=_SUBTEXT)
        name = (p.name if p and p.name else
                (urllib.parse.urlparse(self._base_url.get()).hostname or "API"))
        self._privacy.configure(text=t("settings.ai_privacy", provider=name) if cloud else "")

    def _forget_key(self) -> None:
        self._forget_key_on_save = True
        self._api_key.delete(0, "end")
        self._render_provider()

    def _open_keys_page(self) -> None:
        p = providers.PROVIDERS.get(self.provider())
        if p and p.keys_url:
            webbrowser.open(p.keys_url)

    def _test_ai(self) -> None:
        """Ask the provider for its models (background thread) and fill the list."""
        if not self._app.on_ai_test:
            return
        provider, url, key = self.provider(), self._base_url.get(), self._api_key.get()
        self._test_btn.configure(state="disabled")
        self._test_label.configure(text=t("settings.ai_testing"), text_color=_SUBTEXT)

        def work() -> None:
            models, error = self._app.on_ai_test(provider, url, key)
            self._app.call_soon(lambda: self._show_test(provider, models, error))

        threading.Thread(target=work, name="fluxus-ai-test", daemon=True).start()

    def _show_test(self, provider: str, models: list[str], error: str) -> None:
        if not self.winfo_exists():
            return
        self._test_btn.configure(state="normal")
        if provider != self.provider():
            return                                       # changed meanwhile
        if error or not models:
            self._test_label.configure(text=t("settings.ai_test_fail", error=error[:90] or "?"),
                                       text_color=_ERROR)
            return
        self._ai_model.configure(values=models)
        if not self._ai_model.get():
            self._ai_model.set(providers.default_model(provider, models))
        self._test_label.configure(text=t("settings.ai_test_ok", count=len(models)),
                                   text_color="#4caf50")

    def _render_hold(self) -> None:
        self._hold_label.configure(text=t("settings.seconds", value=f"{self._hold.get():.1f}"))

    def _render_timeout(self) -> None:
        self._timeout_label.configure(text=t("settings.seconds", value=round(self._timeout.get())))

    def _load_defaults(self) -> None:
        defaults = self._app.settings_defaults() if self._app.settings_defaults else None
        if defaults:
            self._show(defaults)
            self._error.configure(text="")

    # ── Hotkey capture ────────────────────────────────────────────────────────

    def _start_capture(self) -> None:
        self._capturing = True
        self._app.hotkey_paused = True
        self._hotkey_label.configure(text=t("settings.hotkey_press"), text_color=_SUBTEXT)
        self._error.configure(text="")
        self.bind("<KeyPress>", self._on_key)
        self.focus_force()

    def _on_key(self, event) -> str:
        if event.keysym == "Escape":
            self._end_capture()
            return "break"
        combo = combo_from_event(event.keysym, event.keycode, event.state)
        if combo is None:
            return "break"                       # a modifier alone: wait for the key
        if needs_modifier(combo):
            self._error.configure(text=t("settings.hotkey_need_modifier"))
            return "break"
        self._hotkey = combo
        self._end_capture()
        return "break"

    def _end_capture(self) -> None:
        self._capturing = False
        self._app.hotkey_paused = False
        self.unbind("<KeyPress>")
        self._hotkey_label.configure(text=self._hotkey, text_color=_TEXT)

    # ── Save / close ──────────────────────────────────────────────────────────

    def save(self) -> None:
        if self._capturing:
            self._end_capture()
        error = (self._app.on_settings_save({**self.values(), **self.secrets()})
                 if self._app.on_settings_save else None)
        if error:
            self._error.configure(text=f"✗ {error}")
            return
        self.close()

    def close(self) -> None:
        if self._capturing:
            self._end_capture()
        self._app._settings_window = None
        self.destroy()
