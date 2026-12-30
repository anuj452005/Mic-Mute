from __future__ import annotations

import pytest

from micmute.audio.base import AudioBackendError
from micmute.audio.windows import WindowsAudioBackend
from micmute.models import DeviceState


class FakeEndpointVolume:
    def __init__(self, muted: bool = False) -> None:
        self.muted = muted
        self.writes: list[bool] = []
        self.ignore_writes = False

    def GetMute(self) -> int:
        return int(self.muted)

    def SetMute(self, muted: int, _context) -> None:
        self.writes.append(bool(muted))
        if not self.ignore_writes:
            self.muted = bool(muted)


class FakeEndpoint:
    def __init__(self, device_id: str, name: str, muted: bool = False) -> None:
        self.id = device_id
        self.FriendlyName = name
        self.EndpointVolume = FakeEndpointVolume(muted)


class FakeAudioUtilities:
    capture_flow = "capture"
    active_state = "active"

    def __init__(self, devices: list[FakeEndpoint], default_id: str | None = None) -> None:
        self.devices = devices
        self.default_id = default_id
        self.calls: list[tuple[str, str]] = []

    def GetAllDevices(self, data_flow: str, device_state: str) -> list[FakeEndpoint]:
        self.calls.append((data_flow, device_state))
        return list(self.devices)

    def GetMicrophone(self) -> FakeEndpoint | None:
        return next((device for device in self.devices if device.id == self.default_id), None)


def backend_for(*devices: FakeEndpoint, default_id: str = "mic-1") -> tuple[WindowsAudioBackend, FakeAudioUtilities]:
    utilities = FakeAudioUtilities(list(devices), default_id)
    return (
        WindowsAudioBackend(
            utilities,
            capture_flow=FakeAudioUtilities.capture_flow,
            active_state=FakeAudioUtilities.active_state,
        ),
        utilities,
    )


def test_enumerates_active_capture_devices_and_marks_default() -> None:
    backend, utilities = backend_for(
        FakeEndpoint("mic-1", "Desk Microphone"),
        FakeEndpoint("mic-2", "Headset"),
    )

    devices = backend.list_devices()

    assert [device.id for device in devices] == ["mic-1", "mic-2"]
    assert devices[0].is_default is True
    assert devices[1].is_default is False
    assert utilities.calls == [("capture", "active")]


@pytest.mark.parametrize(
    ("muted", "expected"),
    [(False, DeviceState.LIVE), (True, DeviceState.MUTED)],
)
def test_reads_endpoint_mute_state(muted: bool, expected: DeviceState) -> None:
    backend, _ = backend_for(FakeEndpoint("mic-1", "Desk Microphone", muted))

    assert backend.get_device_state("mic-1") is expected


def test_set_muted_changes_and_rereads_the_real_endpoint() -> None:
    endpoint = FakeEndpoint("mic-1", "Desk Microphone")
    backend, _ = backend_for(endpoint)

    assert backend.set_muted("mic-1", True) is DeviceState.MUTED
    assert backend.set_muted("mic-1", False) is DeviceState.LIVE
    assert endpoint.EndpointVolume.writes == [True, False]


def test_missing_endpoint_volume_is_explicitly_unsupported() -> None:
    endpoint = FakeEndpoint("mic-1", "Desk Microphone")
    endpoint.EndpointVolume = None
    backend, _ = backend_for(endpoint)

    assert backend.list_devices()[0].state is DeviceState.UNSUPPORTED
    with pytest.raises(AudioBackendError, match="cannot be muted"):
        backend.set_muted("mic-1", True)


def test_disconnected_device_raises_instead_of_muting_another_endpoint() -> None:
    backend, utilities = backend_for(FakeEndpoint("mic-1", "Desk Microphone"))
    utilities.devices.clear()

    with pytest.raises(AudioBackendError, match="not connected"):
        backend.set_muted("mic-1", True)


def test_ignored_write_is_returned_as_live_not_as_muted() -> None:
    endpoint = FakeEndpoint("mic-1", "Desk Microphone")
    endpoint.EndpointVolume.ignore_writes = True
    backend, _ = backend_for(endpoint)

    assert backend.set_muted("mic-1", True) is DeviceState.LIVE


def test_windows_api_errors_remain_failures() -> None:
    class BrokenUtilities(FakeAudioUtilities):
        def GetAllDevices(self, data_flow: str, device_state: str):
            raise RuntimeError("Windows audio unavailable")

    backend = WindowsAudioBackend(
        BrokenUtilities([], None),
        capture_flow="capture",
        active_state="active",
    )

    with pytest.raises(AudioBackendError, match="Windows audio unavailable"):
        backend.list_devices()
