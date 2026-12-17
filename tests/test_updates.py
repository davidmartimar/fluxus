"""Update check: one GitHub request (faked here), a notice and a ☰ entry; nothing is
ever downloaded or installed. conftest blocks the network for every test."""

import pytest

from config import settings
from src import updates
from tests.test_pipeline import env  # noqa: F401 (fixture)

RELEASE = {"tag_name": "v9.9.0", "html_url": "https://github.com/davidmartimar/fluxus/releases/tag/v9.9.0"}


@pytest.fixture
def github(monkeypatch):
    answers = {"release": dict(RELEASE)}

    def fetch(url, timeout=6.0):
        assert url == updates.LATEST_URL
        return answers["release"]

    monkeypatch.setattr(updates, "_fetch_json", fetch)
    return answers


@pytest.mark.parametrize("text, expected", [
    ("v1.0.1", (1, 0, 1)), ("1.2", (1, 2, 0)), ("v2.0.0-beta.1", (2, 0, 0)), ("10.4.7", (10, 4, 7)),
])
def test_parse_version(text, expected):
    assert updates.parse_version(text) == expected


def test_newer_release_is_reported(github):
    release = updates.check("1.0.1")
    assert release == updates.Release("9.9.0", RELEASE["html_url"])


@pytest.mark.parametrize("current", ["9.9.0", "9.10.0", "10.0.0"])
def test_same_or_older_release_is_not_reported(github, current):
    assert updates.check(current) is None


def test_version_comparison_is_numeric_not_text(github):
    github["release"]["tag_name"] = "v1.10.0"
    assert updates.check("1.9.0") is not None          # "1.10" > "1.9" numerically


@pytest.mark.parametrize("bad", [{}, {"tag_name": "latest"}, "not json"])
def test_unusable_answers_raise_update_error(monkeypatch, bad):
    monkeypatch.setattr(updates, "_fetch_json", lambda url, timeout=6.0: bad)
    with pytest.raises(updates.UpdateError):
        updates.check("1.0.0")


def test_offline_raises_update_error():
    with pytest.raises(updates.UpdateError):              # conftest: network disabled
        updates.check("1.0.0")


# ── In the app ───────────────────────────────────────────────────────────────

def labels(menu):
    return [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
            if menu.type(i) in ("command", "checkbutton", "cascade")]


@pytest.mark.gui
def test_startup_check_announces_and_offers_download(env, github, monkeypatch, command_effects):
    monkeypatch.setattr(settings, "UPDATE_CHECK", True)

    def scenario(app):
        yield 0.5
        assert app.update_available == ("9.9.0", RELEASE["html_url"])
        assert app._status_label.cget("text") == "⬆ FLUXUS 9.9.0 disponible · ☰ para descargar"
        menu = app._build_command_menu()
        assert labels(menu)[0] == "⬆  Descargar FLUXUS 9.9.0"
        menu.invoke(0); yield 0.1                             # opens the release page
        assert command_effects.urls == [RELEASE["html_url"]]
        menu.destroy()

    env.run(scenario)


@pytest.mark.gui
def test_no_startup_check_when_disabled(env, github, monkeypatch):
    calls = []
    monkeypatch.setattr(updates, "_fetch_json", lambda url, timeout=6.0: calls.append(url) or RELEASE)

    def scenario(app):
        yield 0.5
        assert calls == [] and app.update_available is None

    env.run(scenario)                                         # conftest: UPDATE_CHECK False


@pytest.mark.gui
def test_manual_check_up_to_date(env, github):
    from src.version import __version__

    github["release"]["tag_name"] = f"v{__version__}"

    def scenario(app):
        yield 0.3
        menu = app._build_command_menu()
        assert "🔄  Buscar actualizaciones" in labels(menu)
        assert not any(lbl.startswith("⬆") for lbl in labels(menu))
        app.on_check_updates(); yield 0.4
        assert app._status_label.cget("text") == f"✓ Tienes la última versión ({__version__})"
        menu.destroy()

    env.run(scenario)


@pytest.mark.gui
def test_manual_check_offline_is_reported(env):
    def scenario(app):
        yield 0.3
        app.on_check_updates(); yield 0.4                     # conftest: no network
        assert app._status_label.cget("text") == "✗ No se pudo comprobar si hay actualizaciones"

    env.run(scenario)


@pytest.mark.gui
def test_startup_check_offline_stays_quiet(env, monkeypatch):
    monkeypatch.setattr(settings, "UPDATE_CHECK", True)

    def scenario(app):
        yield 0.5
        assert app.update_available is None
        assert not app._status_label.cget("text").startswith("✗")

    env.run(scenario)
