"""Compact mode right-click menu: switch ⚡ command mode ↔ dictation, run a command
from ☰, expand. Browser/keys are fakes (conftest.command_effects)."""

import pytest

from src.commands.actions import SITES
from src.prefs import Prefs
from tests.helpers import event
from tests.test_pipeline import env  # noqa: F401 (fixture)

pytestmark = pytest.mark.gui


def labels(menu):
    return [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
            if menu.type(i) in ("command", "cascade")]


def entry(menu, label):
    return next(i for i in range(menu.index("end") + 1)
                if menu.type(i) in ("command", "cascade") and menu.entrycget(i, "label") == label)


def test_menu_switches_mode_and_persists(env, data_dir):
    def scenario(app):
        yield 0.3
        app.set_compact(True); yield 0.1
        menu = app._build_compact_menu()
        assert labels(menu) == ["⚡  Cambiar a modo Comando", "☰  Comandos", "⤢  Expandir"]
        menu.invoke(entry(menu, "⚡  Cambiar a modo Comando")); menu.destroy()
        assert app.command_mode and app.compact                       # stays compact
        assert app._compact_look()[2] == "⚡"                         # blue ⚡ button
        menu = app._build_compact_menu()
        assert labels(menu)[0] == "●  Cambiar a dictado"
        menu.destroy()

    env.run(scenario)
    assert Prefs().get("command_mode") is True


def test_orders_from_compact_mode(env, command_effects):
    def scenario(app):
        yield 0.3
        app.set_compact(True); yield 0.1
        menu = app._build_compact_menu()
        menu.invoke(entry(menu, "⚡  Cambiar a modo Comando")); menu.destroy()
        env.stt.text = "Abre YouTube."
        cx, cy = app._compact_pos[0] + 30, app._compact_pos[1] + 30
        app._on_compact_press(event(cx, cy)); app._on_compact_release(None); yield 0.1
        assert app._compact_look()[2] == "■"
        app._on_compact_press(event(cx, cy)); app._on_compact_release(None); yield 0.7
        assert command_effects.urls == [SITES["youtube"]] and env.deliveries == []
        assert app._compact_look()[2] == "⚡"                         # flash ⚡ / idle ⚡

    env.run(scenario)


def test_commands_submenu_runs_and_is_a_child_of_the_menu(env, command_effects):
    def scenario(app):
        yield 0.3
        app.set_compact(True); yield 0.1
        menu = app._build_compact_menu()
        commands = menu.nametowidget(menu.entrycget(entry(menu, "☰  Comandos"), "menu"))
        assert str(commands).startswith(str(menu))   # Tk needs cascades to be children
        webs = commands.nametowidget(commands.entrycget(entry(commands, "🌐 Webs"), "menu"))
        webs.invoke(0); yield 0.3                                     # "YouTube"
        assert command_effects.urls == [SITES["youtube"]]
        assert app.compact                                            # still compact
        menu.destroy()

    env.run(scenario)


def test_expand_and_right_click_binding(env):
    def scenario(app):
        yield 0.3
        app.set_compact(True); yield 0.1
        assert app._compact_btn.bind("<Button-3>")
        menu = app._build_compact_menu()
        menu.invoke(entry(menu, "⤢  Expandir")); menu.destroy(); yield 0.1
        assert not app.compact

    env.run(scenario)
