from __future__ import annotations

import ctypes

import pytest

from micmute.audio.macos import AudioBackendError, MacOSAudioBackend, _CoreAudioLibrary
from micmute.models import DeviceState


class FakeCoreAudio:
    def __init__(self) -> None:
        self.default_input = 10
        self.names = {10: "Built-in Microphone", 20: "USB Microphone", 30: "Speakers"}
        self.uids = {10: "builtin", 20: "usb", 30: "speakers"}
        self.input_devices = {10, 20}
        self.settable = {
            10: {"mute": True, "volume": True},
            20: {"mute": False, "volume": True},
            30: {"mute": True, "volume": True},
        }
        self.mutes = {10: False, 30: False}
        self.volumes = {10: 0.7, 20: 0.4}

    def get_device_ids(self) -> list[int]:
        return list(self.names)

    def get_default_input_device(self) -> int:
        return self.default_input

    def get_device_uid(self, device_id: int) -> str:
        return self.uids[device_id]

    def get_device_name(self, device_id: int) -> str:
        return self.names[device_id]

    def has_input_streams(self, device_id: int) -> bool:
        return device_id in self.input_devices

    def is_settable(self, device_id: int, control: str) -> bool:
        return self.settable[device_id][control]

    def get_mute(self, device_id: int) -> bool:
        return self.mutes[device_id]

    def set_mute(self, device_id: int, muted: bool) -> None:
        self.mutes[device_id] = muted

    def get_volume(self, device_id: int) -> float:
        return self.volumes[device_id]

    def set_volume(self, device_id: int, volume: float) -> None:
        self.volumes[device_id] = volume


def test_enumerates_only_inputs_with_stable_uids_and_default_flag() -> None:
    backend = MacOSAudioBackend(FakeCoreAudio())

    devices = backend.list_devices()

    assert [device.id for device in devices] == ["builtin", "usb"]
    assert devices[0].is_default is True
    assert devices[1].is_default is False
    assert devices[0].supports_mute is True
    assert devices[1].supports_mute is True


def test_hardware_mute_state_takes_precedence() -> None:
    api = FakeCoreAudio()
    api.mutes[10] = True
    api.volumes[10] = 0.8
    backend = MacOSAudioBackend(api)

    assert backend.get_device_state("builtin") is DeviceState.MUTED


def test_zero_volume_is_a_muted_fallback_state() -> None:
    api = FakeCoreAudio()
    api.volumes[20] = 0.0
    backend = MacOSAudioBackend(api)

    assert backend.get_device_state("usb") is DeviceState.MUTED


def test_volume_fallback_restores_the_previous_nonzero_volume() -> None:
    api = FakeCoreAudio()
    backend = MacOSAudioBackend(api)

    assert backend.set_muted("usb", True) is DeviceState.MUTED
    assert api.volumes[20] == 0.0

    assert backend.set_muted("usb", False) is DeviceState.LIVE
    assert api.volumes[20] == pytest.approx(0.4)


def test_unmuting_an_originally_zero_volume_uses_a_safe_audible_default() -> None:
    api = FakeCoreAudio()
    api.volumes[20] = 0.0
    backend = MacOSAudioBackend(api)

    assert backend.set_muted("usb", False) is DeviceState.LIVE
    assert api.volumes[20] == pytest.approx(0.5)


def test_uncontrollable_device_is_explicitly_unsupported() -> None:
    api = FakeCoreAudio()
    api.settable[20] = {"mute": False, "volume": False}
    backend = MacOSAudioBackend(api)

    assert backend.list_devices()[1].state is DeviceState.UNSUPPORTED
    with pytest.raises(AudioBackendError, match="cannot be muted"):
        backend.set_muted("usb", True)


def test_disconnected_device_raises_instead_of_operating_on_another_device() -> None:
    api = FakeCoreAudio()
    backend = MacOSAudioBackend(api)
    del api.uids[20]
    del api.names[20]
    api.input_devices.remove(20)

    with pytest.raises(AudioBackendError, match="not connected"):
        backend.set_muted("usb", True)


def test_low_level_api_errors_remain_failures() -> None:
    class BrokenCoreAudio(FakeCoreAudio):
        def get_mute(self, device_id: int) -> bool:
            raise RuntimeError("Core Audio unavailable")

    backend = MacOSAudioBackend(BrokenCoreAudio())

    with pytest.raises(AudioBackendError, match="Core Audio unavailable"):
        backend.get_device_state("builtin")


class FakeInputVolumeScript:
    def __init__(self) -> None:
        self.volume = 0.44
        self.writes: list[float] = []

    def get_default_input_volume(self) -> float:
        return self.volume

    def set_default_input_volume(self, volume: float) -> None:
        self.writes.append(volume)
        self.volume = volume


def test_default_device_uses_sound_settings_when_core_audio_controls_are_unavailable() -> None:
    api = FakeCoreAudio()
    api.settable[10] = {"mute": False, "volume": False}
    script = FakeInputVolumeScript()
    backend = MacOSAudioBackend(api, script)

    device = backend.list_devices()[0]
    assert device.supports_mute is True
    assert device.state is DeviceState.LIVE

    assert backend.set_muted("builtin", True) is DeviceState.MUTED
    assert script.volume == 0.0

    assert backend.set_muted("builtin", False) is DeviceState.LIVE
    assert script.volume == pytest.approx(0.44)


def test_sound_settings_fallback_does_not_claim_control_of_nondefault_devices() -> None:
    api = FakeCoreAudio()
    api.settable[20] = {"mute": False, "volume": False}
    script = FakeInputVolumeScript()
    backend = MacOSAudioBackend(api, script)

    assert backend.list_devices()[1].state is DeviceState.UNSUPPORTED
    with pytest.raises(AudioBackendError, match="cannot be muted"):
        backend.set_muted("usb", True)


def test_sound_settings_errors_are_not_reported_as_muted() -> None:
    class BrokenScript(FakeInputVolumeScript):
        def set_default_input_volume(self, volume: float) -> None:
            raise RuntimeError("Sound settings unavailable")

    api = FakeCoreAudio()
    api.settable[10] = {"mute": False, "volume": False}
    backend = MacOSAudioBackend(api, BrokenScript())

    with pytest.raises(AudioBackendError, match="Sound settings unavailable"):
        backend.set_muted("builtin", True)


def test_system_properties_use_the_core_audio_system_object() -> None:
    seen_object_ids: list[int] = []

    class FakeAudioFunction:
        def __call__(self, object_id, _address, _qualifier_size, _qualifier, size, output):
            seen_object_ids.append(object_id)
            ctypes.cast(output, ctypes.POINTER(ctypes.c_uint32))[0] = 42
            size._obj.value = 4
            return 0

    library = _CoreAudioLibrary.__new__(_CoreAudioLibrary)
    library.audio = type("FakeAudio", (), {"AudioObjectGetPropertyData": FakeAudioFunction()})()

    assert library.get_default_input_device() == 42
    assert seen_object_ids == [1]
