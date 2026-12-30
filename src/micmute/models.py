from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class DeviceState(str, Enum):
    LIVE = "live"
    MUTED = "muted"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class MuteMode(str, Enum):
    TOGGLE = "toggle"
    PUSH_TO_TALK = "push_to_talk"
    HOLD_TO_MUTE = "hold_to_mute"


@dataclass(frozen=True, slots=True)
class AudioDevice:
    id: str
    name: str
    is_default: bool
    supports_mute: bool
    state: DeviceState


@dataclass(frozen=True, slots=True)
class DeviceResult:
    device: AudioDevice
    state: DeviceState
    detail: str = ""


@dataclass(frozen=True, slots=True)
class AggregateStatus:
    state: DeviceState
    message: str
    results: tuple[DeviceResult, ...]
