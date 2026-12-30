from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_config_path

from micmute.hotkeys import normalize_hotkey
from micmute.models import MuteMode


class SettingsError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class AppSettings:
    hotkey: str = "<ctrl>+<alt>+m"
    mode: MuteMode = MuteMode.TOGGLE
    selected_device_ids: frozenset[str] = field(default_factory=frozenset)
    excluded_device_ids: frozenset[str] = field(default_factory=frozenset)
    restore_on_exit: bool = True
    audio_cues: bool = False
    show_indicator: bool = True
    start_at_login: bool = False

    def to_dict(self) -> dict:
        return {
            "hotkey": self.hotkey,
            "mode": self.mode.value,
            "selected_device_ids": sorted(self.selected_device_ids),
            "excluded_device_ids": sorted(self.excluded_device_ids),
            "restore_on_exit": self.restore_on_exit,
            "audio_cues": self.audio_cues,
            "show_indicator": self.show_indicator,
            "start_at_login": self.start_at_login,
        }

    @classmethod
    def from_dict(cls, data: dict) -> AppSettings:
        if not isinstance(data, dict):
            raise SettingsError("Settings must be a JSON object")
        defaults = cls()
        try:
            hotkey = normalize_hotkey(data.get("hotkey", defaults.hotkey))
        except ValueError as error:
            raise SettingsError(f"Invalid hotkey: {error}") from error
        try:
            mode = MuteMode(data.get("mode", defaults.mode.value))
        except ValueError as error:
            raise SettingsError("Invalid mode") from error
        return cls(
            hotkey=hotkey,
            mode=mode,
            selected_device_ids=_device_ids(data, "selected_device_ids"),
            excluded_device_ids=_device_ids(data, "excluded_device_ids"),
            restore_on_exit=_boolean(data, "restore_on_exit", defaults.restore_on_exit),
            audio_cues=_boolean(data, "audio_cues", defaults.audio_cues),
            show_indicator=_boolean(data, "show_indicator", defaults.show_indicator),
            start_at_login=_boolean(data, "start_at_login", defaults.start_at_login),
        )


def _device_ids(data: dict, key: str) -> frozenset[str]:
    value = data.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise SettingsError(f"{key} must be a list of non-empty strings")
    return frozenset(value)


def _boolean(data: dict, key: str, default: bool) -> bool:
    value = data.get(key, default)
    if type(value) is not bool:
        raise SettingsError(f"{key} must be true or false")
    return value


class SettingsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_settings_path()

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return AppSettings.from_dict(data)
        except SettingsError:
            raise
        except (OSError, json.JSONDecodeError) as error:
            raise SettingsError(f"Could not read settings: {error}") from error

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(settings.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.chmod(temporary, 0o600)
        temporary.replace(self.path)


def default_settings_path() -> Path:
    return user_config_path("Mic Mute", appauthor=False) / "settings.json"
