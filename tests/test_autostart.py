from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from micmute.autostart import (
    AutoStartError,
    MacOSAutoStart,
    WindowsAutoStart,
    find_app_bundle,
    windows_launch_command,
)


class FakeScriptRunner:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, script: str) -> None:
        self.calls.append(script)


def test_finds_the_macos_app_bundle_from_its_executable() -> None:
    executable = Path("/Applications/Mic Mute.app/Contents/MacOS/Mic Mute")

    assert find_app_bundle(executable) == Path("/Applications/Mic Mute.app")


def test_macos_login_item_is_added_idempotently_and_removed() -> None:
    runner = FakeScriptRunner()
    manager = MacOSAutoStart(
        app_path=Path("/Applications/Mic Mute.app"),
        runner=runner,
    )

    manager.set_enabled(True)
    manager.set_enabled(False)

    assert len(runner.calls) == 3
    assert "if exists" in runner.calls[0]
    assert 'delete login item "Mic Mute"' in runner.calls[0]
    assert 'path:"/Applications/Mic Mute.app"' in runner.calls[1]
    assert "if exists" in runner.calls[2]
    assert 'delete login item "Mic Mute"' in runner.calls[2]


def test_macos_login_item_requires_a_packaged_app() -> None:
    manager = MacOSAutoStart(app_path=None, runner=FakeScriptRunner())

    with pytest.raises(AutoStartError, match="packaged"):
        manager.set_enabled(True)


class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = 1
    REG_SZ = "string"

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.closed = False

    def OpenKey(self, root, path, reserved, access):
        assert root == self.HKEY_CURRENT_USER
        assert path == r"Software\Microsoft\Windows\CurrentVersion\Run"
        assert reserved == 0
        assert access == self.KEY_SET_VALUE
        return self

    def SetValueEx(self, key, name, reserved, value_type, value) -> None:
        assert key is self
        assert reserved == 0
        assert value_type == self.REG_SZ
        self.values[name] = value

    def DeleteValue(self, key, name) -> None:
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def CloseKey(self, key) -> None:
        assert key is self
        self.closed = True


def test_windows_packaged_launch_command_does_not_add_module_arguments() -> None:
    command = windows_launch_command(r"C:\\Apps\\Mic Mute\\Mic Mute.exe")

    assert command == subprocess.list2cmdline([r"C:\\Apps\\Mic Mute\\Mic Mute.exe"])
    assert "-m" not in command


def test_windows_login_item_is_registered_and_removed() -> None:
    registry = FakeWinreg()
    manager = WindowsAutoStart(
        command='"C:\\Apps\\Mic Mute\\micmute.exe"',
        registry=registry,
    )

    manager.set_enabled(True)
    assert registry.values["Mic Mute"] == '"C:\\Apps\\Mic Mute\\micmute.exe"'

    manager.set_enabled(False)
    assert registry.values == {}
    assert registry.closed is True

    manager.set_enabled(False)
