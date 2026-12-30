from __future__ import annotations

import json

from micmute.app import main
from micmute.models import AudioDevice, DeviceState, MuteMode
from micmute.settings import AppSettings, SettingsStore


class CliBackend:
    def __init__(self) -> None:
        self.devices = [
            AudioDevice("mic-1", "Desk Mic", True, True, DeviceState.LIVE),
            AudioDevice("mic-2", "Headset", False, True, DeviceState.MUTED),
        ]

    def list_devices(self):
        return self.devices

    def get_device_state(self, device_id: str) -> DeviceState:
        return next(device.state for device in self.devices if device.id == device_id)

    def set_muted(self, device_id: str, muted: bool) -> DeviceState:
        raise AssertionError("Read-only CLI commands must not change device state")


def test_public_list_devices_command_returns_real_backend_data(capsys) -> None:
    result = main(["--list-devices", "--json"], backend=CliBackend())

    payload = json.loads(capsys.readouterr().out)
    assert result == 0
    assert payload == [
        {
            "id": "mic-1",
            "name": "Desk Mic",
            "is_default": True,
            "supports_mute": True,
            "state": "live",
        },
        {
            "id": "mic-2",
            "name": "Headset",
            "is_default": False,
            "supports_mute": True,
            "state": "muted",
        },
    ]


def test_public_status_command_uses_saved_device_selection(tmp_path, capsys) -> None:
    path = tmp_path / "settings.json"
    SettingsStore(path).save(AppSettings(selected_device_ids=frozenset({"mic-2"})))

    result = main(["--status", "--json"], backend=CliBackend(), settings_path=path)

    payload = json.loads(capsys.readouterr().out)
    assert result == 0
    assert payload["state"] == "muted"
    assert [device["id"] for device in payload["devices"]] == ["mic-2"]


def test_public_status_reports_unknown_when_no_devices_are_selected(tmp_path, capsys) -> None:
    path = tmp_path / "settings.json"
    SettingsStore(path).save(AppSettings(selected_device_ids=frozenset({"missing"})))

    result = main(["--status", "--json"], backend=CliBackend(), settings_path=path)

    payload = json.loads(capsys.readouterr().out)
    assert result == 0
    assert payload["state"] == "unknown"
    assert payload["devices"] == []


def test_desktop_smoke_test_opens_and_closes_through_public_entry_point(tmp_path) -> None:
    result = main(
        ["--smoke-test"],
        backend=CliBackend(),
        settings_path=tmp_path / "settings.json",
    )

    assert result == 0
