from __future__ import annotations

import json

import pytest

from micmute.models import MuteMode
from micmute.settings import AppSettings, SettingsError, SettingsStore


def test_missing_settings_file_returns_safe_defaults(tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")

    settings = store.load()

    assert settings.hotkey == "<ctrl>+<alt>+m"
    assert settings.mode is MuteMode.TOGGLE
    assert settings.restore_on_exit is True
    assert settings.audio_cues is False


def test_settings_round_trip_preserves_mode_shortcut_and_device_rules(tmp_path) -> None:
    path = tmp_path / "nested" / "settings.json"
    store = SettingsStore(path)
    expected = AppSettings(
        hotkey="<cmd>+<shift>+k",
        mode=MuteMode.PUSH_TO_TALK,
        selected_device_ids=frozenset({"mic-1", "mic-2"}),
        excluded_device_ids=frozenset({"mic-2"}),
        restore_on_exit=False,
        audio_cues=True,
        show_indicator=False,
        start_at_login=True,
    )

    store.save(expected)

    assert store.load() == expected
    assert path.stat().st_mode & 0o777 == 0o600


def test_malformed_json_raises_and_does_not_overwrite_the_file(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")
    store = SettingsStore(path)

    with pytest.raises(SettingsError, match="Could not read settings"):
        store.load()

    assert path.read_text(encoding="utf-8") == "{broken"


@pytest.mark.parametrize("mode", ["sometimes", "", None, 3])
def test_invalid_mode_is_rejected(tmp_path, mode) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"mode": mode}), encoding="utf-8")

    with pytest.raises(SettingsError, match="mode"):
        SettingsStore(path).load()


def test_device_ids_must_be_lists_of_strings(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"selected_device_ids": ["good", 4]}), encoding="utf-8")

    with pytest.raises(SettingsError, match="selected_device_ids"):
        SettingsStore(path).load()


def test_boolean_flags_are_not_coerced_from_strings(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"restore_on_exit": "false"}), encoding="utf-8")

    with pytest.raises(SettingsError, match="restore_on_exit"):
        SettingsStore(path).load()
