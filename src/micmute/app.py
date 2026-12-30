from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from micmute import __version__
from micmute.audio.base import AudioBackend, AudioBackendError
from micmute.controller import MuteController
from micmute.settings import SettingsError, SettingsStore


def create_audio_backend() -> AudioBackend:
    if sys.platform == "darwin":
        from micmute.audio.macos import MacOSAudioBackend

        return MacOSAudioBackend()
    if sys.platform == "win32":
        from micmute.audio.windows import WindowsAudioBackend

        return WindowsAudioBackend()
    raise AudioBackendError(f"Unsupported operating system: {sys.platform}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="micmute", description="Global, local microphone mute")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument("--list-devices", action="store_true")
    commands.add_argument("--status", action="store_true")
    commands.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true")
    return parser


def main(
    argv: list[str] | None = None,
    *,
    backend: AudioBackend | None = None,
    settings_path: Path | None = None,
) -> int:
    args = _parser().parse_args(argv)
    try:
        backend = backend or create_audio_backend()
        if args.list_devices:
            devices = backend.list_devices()
            if args.json:
                print(json.dumps([_device_dict(device) for device in devices]))
            else:
                for device in devices:
                    default = " (default)" if device.is_default else ""
                    print(f"{device.name}{default}: {device.state.value} [{device.id}]")
            return 0

        store = SettingsStore(settings_path)
        settings = store.load()
        controller = MuteController(
            backend,
            selected_device_ids=settings.selected_device_ids,
            excluded_device_ids=settings.excluded_device_ids,
            restore_on_exit=settings.restore_on_exit,
        )
        if args.status:
            status = controller.refresh()
            if args.json:
                print(
                    json.dumps(
                        {
                            "state": status.state.value,
                            "message": status.message,
                            "devices": [
                                {**_device_dict(result.device), "state": result.state.value}
                                for result in status.results
                            ],
                        }
                    )
                )
            else:
                print(status.message)
            return 0

        from PySide6.QtWidgets import QApplication

        from micmute.ui import DesktopApp

        if args.smoke_test:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        application = QApplication.instance() or QApplication([])
        application.setApplicationName("Mic Mute")
        desktop = DesktopApp(
            application,
            backend,
            settings,
            store,
            start_hotkeys=not args.smoke_test,
        )
        return desktop.run(smoke=args.smoke_test)
    except (AudioBackendError, SettingsError, ValueError) as error:
        print(f"micmute: {error}", file=sys.stderr)
        return 2


def _device_dict(device) -> dict:
    return {
        "id": device.id,
        "name": device.name,
        "is_default": device.is_default,
        "supports_mute": device.supports_mute,
        "state": device.state.value,
    }


if __name__ == "__main__":
    raise SystemExit(main())
