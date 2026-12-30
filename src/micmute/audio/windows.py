from __future__ import annotations

import sys

from micmute.audio.base import AudioBackendError
from micmute.models import AudioDevice, DeviceState


class WindowsAudioBackend:
    def __init__(
        self,
        audio_utilities=None,
        *,
        capture_flow: int | None = None,
        active_state: int | None = None,
    ) -> None:
        if audio_utilities is None:
            if sys.platform != "win32":
                raise AudioBackendError("The Windows audio backend requires Windows")
            from pycaw.constants import DEVICE_STATE, EDataFlow
            from pycaw.utils import AudioUtilities

            audio_utilities = AudioUtilities
            capture_flow = EDataFlow.eCapture.value
            active_state = DEVICE_STATE.ACTIVE.value
        self.audio_utilities = audio_utilities
        self.capture_flow = capture_flow
        self.active_state = active_state

    def list_devices(self) -> list[AudioDevice]:
        try:
            default = self.audio_utilities.GetMicrophone()
            default_id = default.id if default is not None else None
            devices: list[AudioDevice] = []
            for endpoint in self._endpoints():
                volume = endpoint.EndpointVolume
                try:
                    state = self._endpoint_state(endpoint)
                    supports_mute = volume is not None
                except Exception:
                    state = DeviceState.UNKNOWN
                    supports_mute = volume is not None
                devices.append(
                    AudioDevice(
                        id=endpoint.id,
                        name=endpoint.FriendlyName or endpoint.id,
                        is_default=endpoint.id == default_id,
                        supports_mute=supports_mute,
                        state=state,
                    )
                )
            return devices
        except AudioBackendError:
            raise
        except Exception as error:
            raise AudioBackendError(str(error)) from error

    def get_device_state(self, device_id: str) -> DeviceState:
        return self._endpoint_state(self._resolve(device_id))

    def set_muted(self, device_id: str, muted: bool) -> DeviceState:
        endpoint = self._resolve(device_id)
        volume = endpoint.EndpointVolume
        if volume is None:
            raise AudioBackendError(f"{endpoint.FriendlyName or device_id} cannot be muted by Windows")
        try:
            volume.SetMute(int(muted), None)
            return self._endpoint_state(endpoint)
        except Exception as error:
            raise AudioBackendError(str(error)) from error

    def _endpoints(self):
        return self.audio_utilities.GetAllDevices(self.capture_flow, self.active_state)

    def _resolve(self, device_id: str):
        try:
            for endpoint in self._endpoints():
                if endpoint.id == device_id:
                    return endpoint
        except Exception as error:
            raise AudioBackendError(str(error)) from error
        raise AudioBackendError(f"Microphone {device_id} is not connected")

    @staticmethod
    def _endpoint_state(endpoint) -> DeviceState:
        volume = endpoint.EndpointVolume
        if volume is None:
            return DeviceState.UNSUPPORTED
        try:
            return DeviceState.MUTED if volume.GetMute() else DeviceState.LIVE
        except Exception as error:
            raise AudioBackendError(str(error)) from error
