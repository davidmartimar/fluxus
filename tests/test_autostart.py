"""'Iniciar con Windows': the HKCU Run value, via the ☰ menu checkbox.
The registry is the conftest fake (run_key): the real one is never touched."""

import sys

import pytest

from src import autostart
from tests.test_pipeline import env  # noqa: F401 (fixture)

win_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows Run key")


@win_only
def test_enable_disable(run_key):
    assert not autostart.is_enabled()
    autostart.set_enabled(True)
    assert run_key.value == autostart.launch_command() and autostart.is_enabled()
    autostart.set_enabled(False)
    assert run_key.value is None and not autostart.is_enabled()


@win_only
def test_stale_entry_counts_as_off_and_is_replaced(run_key):
    run_key.value = '"C:\\old\\place\\FLUXUS.exe"'          # e.g. a deleted install
    assert not autostart.is_enabled()
    autostart.set_enabled(True)
    assert run_key.value == autostart.launch_command()


def test_launch_command_from_source_uses_pythonw_and_main():
    cmd = autostart.launch_command()
    assert cmd.lower().count('"') == 4 and cmd.endswith('main.py"')
    assert "pythonw.exe" in cmd.lower() or "python" in cmd.lower()


def test_launch_command_when_frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Users\x\AppData\Local\Programs\FLUXUS\FLUXUS.exe")
    assert autostart.launch_command() == r'"C:\Users\x\AppData\Local\Programs\FLUXUS\FLUXUS.exe"'


@win_only
@pytest.mark.gui
def test_menu_checkbox_toggles_start_with_windows(env, run_key):
    def checkbox(menu):
        return next(i for i in range(menu.index("end") + 1)
                    if menu.type(i) == "checkbutton")

    def scenario(app):
        yield 0.3
        menu = app._build_command_menu()
        i = checkbox(menu)
        assert menu.entrycget(i, "label") == "🚀  Iniciar con Windows"
        assert menu._autostart_var.get() is False
        menu.invoke(i); yield 0.1                                  # tick
        assert run_key.value == autostart.launch_command()
        assert app._status_label.cget("text") == "Se iniciará con Windows"
        menu.destroy()
        menu = app._build_command_menu()                            # reopened: shows ticked
        assert menu._autostart_var.get() is True
        menu.invoke(checkbox(menu)); yield 0.1                     # untick
        assert run_key.value is None
        assert app._status_label.cget("text") == "No se iniciará con Windows"
        menu.destroy()

    env.run(scenario)


@win_only
@pytest.mark.gui
def test_registry_error_is_reported(env, run_key, monkeypatch):
    def denied(command):
        raise PermissionError("Acceso denegado")

    monkeypatch.setattr(run_key, "set", denied)

    def scenario(app):
        yield 0.3
        app._toggle_autostart(True); yield 0.1
        assert app._status_label.cget("text").startswith("✗ No se pudo cambiar el inicio")

    env.run(scenario)
