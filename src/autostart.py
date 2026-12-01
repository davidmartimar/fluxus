"""
"Start FLUXUS with Windows": the HKCU ...\\CurrentVersion\\Run value "FLUXUS".

The installer's "Iniciar FLUXUS con Windows" option writes the same value, so the
checkbox in the ☰ menu and the installer stay in sync. Per-user (HKCU): no admin
rights. Registry access goes through `_registry`, which tests replace with a fake —
they never touch the real Run key.
"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "FLUXUS"


class _WinRegistry:
    def get(self) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return winreg.QueryValueEx(key, VALUE_NAME)[0]
        except FileNotFoundError:
            return None

    def set(self, command: str) -> None:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)

    def delete(self) -> None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass


_registry = _WinRegistry()


def supported() -> bool:
    return sys.platform == "win32"


def launch_command() -> str:
    """How Windows should start *this* FLUXUS: the installed exe, or — when running
    from source — the venv's pythonw (no console window) with main.py."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    main = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{pythonw if pythonw.exists() else exe}" "{main}"'


def is_enabled() -> bool:
    """On if the Run value exists and starts *this* FLUXUS (a stale entry pointing
    at a deleted or different copy counts as off, and is replaced when switched on)."""
    if not supported():
        return False
    current = _registry.get()
    return bool(current) and current.strip().lower() == launch_command().lower()


def set_enabled(on: bool) -> None:
    if not supported():
        return
    if on:
        _registry.set(launch_command())
    else:
        _registry.delete()
