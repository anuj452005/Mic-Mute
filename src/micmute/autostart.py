from __future__ import annotations

import subprocess
import sys
from pathlib import Path


class AutoStartError(RuntimeError):
    pass


def find_app_bundle(executable: Path) -> Path | None:
    executable = executable.resolve()
    for path in (executable, *executable.parents):
        if path.suffix == ".app":
            return path
    return None


class MacOSAutoStart:
    def __init__(self, app_path: Path | None = None, *, runner=None) -> None:
        self.app_path = app_path or find_app_bundle(Path(sys.argv[0]))
        self.runner = runner or self._run_script

    def set_enabled(self, enabled: bool) -> None:
        if self.app_path is None:
            raise AutoStartError("Start at login requires a packaged macOS app")
        self.runner(
            'tell application "System Events" to if exists login item "Mic Mute" '
            'then delete login item "Mic Mute"'
        )
        if enabled:
            path = str(self.app_path).replace("\\", "\\\\").replace('"', '\\"')
            self.runner(
                'tell application "System Events" to make login item at end '
                f'with properties {{path:"{path}", name:"Mic Mute", hidden:false}}'
            )

    @staticmethod
    def _run_script(script: str) -> None:
        try:
            subprocess.run(
                ["/usr/bin/osascript", "-e", script],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise AutoStartError(str(error)) from error


class WindowsAutoStart:
    def __init__(self, command: str | None = None, *, registry=None) -> None:
        if registry is None:
            if sys.platform != "win32":
                raise AutoStartError("Windows login items require Windows")
            import winreg

            registry = winreg
        self.registry = registry
        self.command = command or windows_launch_command(sys.executable)

    def set_enabled(self, enabled: bool) -> None:
        key = self.registry.OpenKey(
            self.registry.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            self.registry.KEY_SET_VALUE,
        )
        try:
            if enabled:
                self.registry.SetValueEx(
                    key,
                    "Mic Mute",
                    0,
                    self.registry.REG_SZ,
                    self.command,
                )
            else:
                try:
                    self.registry.DeleteValue(key, "Mic Mute")
                except FileNotFoundError:
                    pass
        finally:
            self.registry.CloseKey(key)


def windows_launch_command(executable: str) -> str:
    arguments = [executable]
    if Path(executable).stem.lower().startswith("python"):
        arguments.extend(["-m", "micmute"])
    return subprocess.list2cmdline(arguments)


def create_autostart_manager():
    if sys.platform == "darwin":
        return MacOSAutoStart()
    if sys.platform == "win32":
        return WindowsAutoStart()
    raise AutoStartError(f"Start at login is unsupported on {sys.platform}")
