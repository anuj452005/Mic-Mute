from __future__ import annotations

from typing import Protocol

from micmute.models import AudioDevice, DeviceState


class AudioBackendError(RuntimeError):
    pass


class AudioBackend(Protocol):
    def list_devices(self) -> list[AudioDevice]: ...

    def get_device_state(self, device_id: str) -> DeviceState: ...

    def set_muted(self, device_id: str, muted: bool) -> DeviceState: ...
