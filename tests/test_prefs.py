import json

from src.prefs import Prefs


def test_defaults_to_empty_and_lives_in_data_dir(data_dir):
    p = Prefs()
    assert p.path == data_dir / "prefs.json"
    assert p.get("compact") is None
    assert p.get("compact", False) is False


def test_update_saves_and_reloads(data_dir):
    Prefs().update(mic_name="Mic B", compute="cpu", auto_paste=False, compact=True,
                   full_pos=(10, 20), compact_pos=[30, 40])
    p = Prefs()
    assert p.get("mic_name") == "Mic B"
    assert p.get("compute") == "cpu"
    assert p.get("auto_paste") is False
    assert p.get("compact") is True
    assert p.get("full_pos") == [10, 20]
    assert p.get("compact_pos") == [30, 40]


def test_invalid_values_and_unknown_keys_are_dropped(data_dir):
    p = Prefs()
    p.update(compute="gpu", compact="yes", full_pos=[1, "a"], compact_pos=[True, 2],
             mic_name="", nonsense=1)
    assert not p.path.exists()  # nothing valid → nothing written
    p.update(compute="cuda", compute2="x")
    assert json.loads(p.path.read_text(encoding="utf-8")) == {"compute": "cuda"}


def test_corrupted_file_falls_back_to_defaults(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "prefs.json").write_text("{not json", encoding="utf-8")
    assert Prefs().get("compact") is None


def test_partially_invalid_file_keeps_valid_entries(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "prefs.json").write_text(
        json.dumps({"compact": "yes", "full_pos": [5, 6], "zz": 1, "compute": "cpu"}), encoding="utf-8"
    )
    p = Prefs()
    assert p.get("compact") is None
    assert p.get("full_pos") == [5, 6]
    assert p.get("compute") == "cpu"


def test_non_dict_json_is_ignored(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "prefs.json").write_text("[1, 2]", encoding="utf-8")
    assert Prefs().get("compute") is None


def test_save_is_atomic_no_tmp_left(data_dir):
    p = Prefs()
    p.update(compute="cpu")
    assert not list(data_dir.glob("*.tmp"))
