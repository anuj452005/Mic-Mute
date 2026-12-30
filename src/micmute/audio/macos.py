from __future__ import annotations

import ctypes
import subprocess
import sys
from typing import Protocol

from micmute.audio.base import AudioBackendError
from micmute.models import AudioDevice, DeviceState


_AUDIO_OBJECT_SYSTEM_OBJECT = 1


class CoreAudioAPI(Protocol):
    def get_device_ids(self) -> list[int]: ...

    def get_default_input_device(self) -> int: ...

    def get_device_uid(self, device_id: int) -> str: ...

    def get_device_name(self, device_id: int) -> str: ...

    def has_input_streams(self, device_id: int) -> bool: ...

    def is_settable(self, device_id: int, control: str) -> bool: ...

    def get_mute(self, device_id: int) -> bool: ...

    def set_mute(self, device_id: int, muted: bool) -> None: ...

    def get_volume(self, device_id: int) -> float: ...

    def set_volume(self, device_id: int, volume: float) -> None: ...


class InputVolumeScript(Protocol):
    def get_default_input_volume(self) -> float: ...

    def set_default_input_volume(self, volume: float) -> None: ...


class MacOSAudioBackend:
    def __init__(
        self,
        api: CoreAudioAPI | None = None,
        input_volume_script: InputVolumeScript | None = None,
    ) -> None:
        self.api = api or _CoreAudioLibrary()
        self.input_volume_script = input_volume_script or _AppleScriptInputVolume()
        self._saved_volumes: dict[str, float] = {}

    def list_devices(self) -> list[AudioDevice]:
        try:
            default_input = self.api.get_default_input_device()
            devices: list[AudioDevice] = []
            for native_id in self.api.get_device_ids():
                if not self.api.has_input_streams(native_id):
                    continue
                uid = self.api.get_device_uid(native_id)
                supports_mute = self._supports_control(native_id)
                devices.append(
                    AudioDevice(
                        id=uid,
                        name=self.api.get_device_name(native_id),
                        is_default=native_id == default_input,
                        supports_mute=supports_mute,
                        state=self._state_for_native_id(native_id),
                    )
                )
            return devices
        except AudioBackendError:
            raise
        except Exception as error:
            raise AudioBackendError(str(error)) from error

    def get_device_state(self, device_id: str) -> DeviceState:
        native_id = self._resolve(device_id)
        return self._state_for_native_id(native_id)

    def set_muted(self, device_id: str, muted: bool) -> DeviceState:
        native_id = self._resolve(device_id)
        try:
            if self.api.is_settable(native_id, "mute"):
                self.api.set_mute(native_id, muted)
            elif self.api.is_settable(native_id, "volume"):
                self._set_volume_muted(device_id, native_id, muted)
            elif self._can_use_sound_settings(native_id):
                self._set_script_muted(device_id, muted)
            else:
                raise AudioBackendError(f"{device_id} cannot be muted by macOS")
            return self._state_for_native_id(native_id)
        except AudioBackendError:
            raise
        except Exception as error:
            raise AudioBackendError(str(error)) from error

    def _resolve(self, device_id: str) -> int:
        try:
            for native_id in self.api.get_device_ids():
                if self.api.has_input_streams(native_id) and self.api.get_device_uid(native_id) == device_id:
                    return native_id
        except Exception as error:
            raise AudioBackendError(str(error)) from error
        raise AudioBackendError(f"Microphone {device_id} is not connected")

    def _supports_control(self, native_id: int) -> bool:
        return (
            self.api.is_settable(native_id, "mute")
            or self.api.is_settable(native_id, "volume")
            or self._can_use_sound_settings(native_id)
        )

    def _can_use_sound_settings(self, native_id: int) -> bool:
        return (
            self.input_volume_script is not None
            and native_id == self.api.get_default_input_device()
        )

    def _state_for_native_id(self, native_id: int) -> DeviceState:
        try:
            if self.api.is_settable(native_id, "mute"):
                return DeviceState.MUTED if self.api.get_mute(native_id) else DeviceState.LIVE
            if self.api.is_settable(native_id, "volume"):
                return DeviceState.MUTED if self.api.get_volume(native_id) == 0 else DeviceState.LIVE
            if self._can_use_sound_settings(native_id):
                volume = self.input_volume_script.get_default_input_volume()
                return DeviceState.MUTED if volume == 0 else DeviceState.LIVE
            return DeviceState.UNSUPPORTED
        except Exception as error:
            raise AudioBackendError(str(error)) from error

    def _set_script_muted(self, device_id: str, muted: bool) -> None:
        current = self.input_volume_script.get_default_input_volume()
        if muted:
            if current > 0:
                self._saved_volumes[device_id] = current
            self.input_volume_script.set_default_input_volume(0.0)
            return
        restored = self._saved_volumes.pop(device_id, None) or current or 0.5
        self.input_volume_script.set_default_input_volume(restored)

    def _set_volume_muted(self, device_id: str, native_id: int, muted: bool) -> None:
        current = self.api.get_volume(native_id)
        if muted:
            if current > 0:
                self._saved_volumes[device_id] = current
            self.api.set_volume(native_id, 0.0)
            return
        restored = self._saved_volumes.pop(device_id, None) or current or 0.5
        self.api.set_volume(native_id, restored)


class _AppleScriptInputVolume:
    def get_default_input_volume(self) -> float:
        result = self._run("input volume of (get volume settings)")
        return int(result.strip()) / 100.0

    def set_default_input_volume(self, volume: float) -> None:
        percentage = round(max(0.0, min(1.0, volume)) * 100)
        self._run(f"set volume input volume {percentage}")

    @staticmethod
    def _run(script: str) -> str:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
        return result.stdout


class _AudioObjectPropertyAddress(ctypes.Structure):
    _fields_ = [
        ("selector", ctypes.c_uint32),
        ("scope", ctypes.c_uint32),
        ("element", ctypes.c_uint32),
    ]


class _CoreAudioLibrary:
    def __init__(self) -> None:
        if sys.platform != "darwin":
            raise AudioBackendError("The macOS audio backend requires macOS")
        self.audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        self.core_foundation = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        self._configure_functions()

    def _configure_functions(self) -> None:
        address_pointer = ctypes.POINTER(_AudioObjectPropertyAddress)
        self.audio.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32,
            address_pointer,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self.audio.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        self.audio.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32,
            address_pointer,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
        ]
        self.audio.AudioObjectGetPropertyData.restype = ctypes.c_int32
        self.audio.AudioObjectSetPropertyData.argtypes = [
            ctypes.c_uint32,
            address_pointer,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        self.audio.AudioObjectSetPropertyData.restype = ctypes.c_int32
        self.audio.AudioObjectIsPropertySettable.argtypes = [
            ctypes.c_uint32,
            address_pointer,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_ubyte),
        ]
        self.audio.AudioObjectIsPropertySettable.restype = ctypes.c_int32
        self.core_foundation.CFStringGetCString.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_long,
            ctypes.c_uint32,
        ]
        self.core_foundation.CFStringGetCString.restype = ctypes.c_ubyte
        self.core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
        self.core_foundation.CFRelease.restype = None

    def get_device_ids(self) -> list[int]:
        address = self._address("dev#")
        size = self._data_size(_AUDIO_OBJECT_SYSTEM_OBJECT, address)
        values = (ctypes.c_uint32 * (size // ctypes.sizeof(ctypes.c_uint32)))()
        self._get_data(_AUDIO_OBJECT_SYSTEM_OBJECT, address, size, values)
        return list(values)

    def get_default_input_device(self) -> int:
        return int(
            self._get_scalar(
                _AUDIO_OBJECT_SYSTEM_OBJECT,
                self._address("dIn "),
                ctypes.c_uint32,
            )
        )

    def get_device_uid(self, device_id: int) -> str:
        return self._get_cfstring(device_id, self._address("uid "))

    def get_device_name(self, device_id: int) -> str:
        return self._get_cfstring(device_id, self._address("lnam"))

    def has_input_streams(self, device_id: int) -> bool:
        try:
            return self._data_size(device_id, self._address("stm#", "inpt")) > 0
        except AudioBackendError:
            return False

    def is_settable(self, device_id: int, control: str) -> bool:
        selector = "mute" if control == "mute" else "volm"
        address = self._address(selector, "inpt")
        settable = ctypes.c_ubyte(0)
        status = self.audio.AudioObjectIsPropertySettable(
            device_id, ctypes.byref(address), 0, None, ctypes.byref(settable)
        )
        return status == 0 and bool(settable.value)

    def get_mute(self, device_id: int) -> bool:
        return bool(self._get_scalar(device_id, self._address("mute", "inpt"), ctypes.c_uint32))

    def set_mute(self, device_id: int, muted: bool) -> None:
        self._set_scalar(device_id, self._address("mute", "inpt"), ctypes.c_uint32(int(muted)))

    def get_volume(self, device_id: int) -> float:
        return float(self._get_scalar(device_id, self._address("volm", "inpt"), ctypes.c_float))

    def set_volume(self, device_id: int, volume: float) -> None:
        self._set_scalar(device_id, self._address("volm", "inpt"), ctypes.c_float(volume))

    def _get_scalar(self, device_id: int, address: _AudioObjectPropertyAddress, value_type):
        value = value_type()
        self._get_data(device_id, address, ctypes.sizeof(value), ctypes.byref(value))
        return value.value

    def _set_scalar(self, device_id: int, address: _AudioObjectPropertyAddress, value) -> None:
        status = self.audio.AudioObjectSetPropertyData(
            device_id,
            ctypes.byref(address),
            0,
            None,
            ctypes.sizeof(value),
            ctypes.byref(value),
        )
        self._check(status, "setting an audio property")

    def _get_cfstring(self, device_id: int, address: _AudioObjectPropertyAddress) -> str:
        reference = ctypes.c_void_p()
        self._get_data(device_id, address, ctypes.sizeof(reference), ctypes.byref(reference))
        if not reference.value:
            return ""
        try:
            buffer = ctypes.create_string_buffer(1024)
            converted = self.core_foundation.CFStringGetCString(
                reference, buffer, len(buffer), 0x08000100
            )
            if not converted:
                raise AudioBackendError("Could not read an audio device name")
            return buffer.value.decode("utf-8")
        finally:
            self.core_foundation.CFRelease(reference)

    def _data_size(self, device_id: int, address: _AudioObjectPropertyAddress) -> int:
        size = ctypes.c_uint32(0)
        status = self.audio.AudioObjectGetPropertyDataSize(
            device_id, ctypes.byref(address), 0, None, ctypes.byref(size)
        )
        self._check(status, "reading an audio property size")
        return size.value

    def _get_data(self, device_id: int, address: _AudioObjectPropertyAddress, size: int, output) -> None:
        actual_size = ctypes.c_uint32(size)
        status = self.audio.AudioObjectGetPropertyData(
            device_id, ctypes.byref(address), 0, None, ctypes.byref(actual_size), output
        )
        self._check(status, "reading an audio property")

    @staticmethod
    def _address(selector: str, scope: str = "glob") -> _AudioObjectPropertyAddress:
        return _AudioObjectPropertyAddress(_fourcc(selector), _fourcc(scope), 0)

    @staticmethod
    def _check(status: int, action: str) -> None:
        if status != 0:
            raise AudioBackendError(f"Core Audio error {status} while {action}")


def _fourcc(value: str) -> int:
    encoded = value.encode("ascii")
    if len(encoded) != 4:
        raise ValueError(f"Invalid FourCC: {value!r}")
    return int.from_bytes(encoded, "big")
