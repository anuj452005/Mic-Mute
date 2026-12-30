from __future__ import annotations

from collections.abc import Iterable

from micmute.audio.base import AudioBackend
from micmute.models import (
    AggregateStatus,
    AudioDevice,
    DeviceResult,
    DeviceState,
    MuteMode,
)


class MuteController:
    def __init__(
        self,
        backend: AudioBackend,
        *,
        selected_device_ids: Iterable[str] = (),
        excluded_device_ids: Iterable[str] = (),
        restore_on_exit: bool = True,
    ) -> None:
        self.backend = backend
        self.selected_device_ids = frozenset(selected_device_ids)
        self.excluded_device_ids = frozenset(excluded_device_ids)
        self.restore_on_exit = restore_on_exit
        self.mode = MuteMode.TOGGLE
        self._shortcut_active = False
        self._initial_states: dict[str, DeviceState] = {}
        self._last_status = AggregateStatus(DeviceState.UNKNOWN, "Microphone status unknown", ())

    def refresh(self) -> AggregateStatus:
        self._last_status = self._collect_status()
        return self._last_status

    def set_device_selection(
        self,
        *,
        selected_device_ids: Iterable[str] = (),
        excluded_device_ids: Iterable[str] = (),
    ) -> AggregateStatus:
        self.selected_device_ids = frozenset(selected_device_ids)
        self.excluded_device_ids = frozenset(excluded_device_ids)
        return self.refresh()

    def set_mode(self, mode: MuteMode) -> None:
        self.mode = mode
        self._shortcut_active = False

    def set_muted(self, muted: bool) -> AggregateStatus:
        errors: dict[str, str] = {}
        for result in self._controlled_devices():
            device = result.device
            if not device.supports_mute or result.state is DeviceState.UNSUPPORTED:
                continue
            try:
                self.backend.set_muted(device.id, muted)
                self.backend.get_device_state(device.id)
            except Exception as error:
                errors[device.id] = str(error)
        self._last_status = self._collect_status(errors)
        return self._last_status

    def toggle(self) -> AggregateStatus:
        current = self.refresh()
        if current.state is DeviceState.LIVE:
            return self.set_muted(True)
        if current.state is DeviceState.MUTED:
            return self.set_muted(False)
        return current

    def shortcut_pressed(self) -> AggregateStatus:
        if self._shortcut_active:
            return self._last_status
        self._shortcut_active = True
        if self.mode is MuteMode.TOGGLE:
            return self.toggle()
        if self.mode is MuteMode.PUSH_TO_TALK:
            return self.set_muted(False)
        return self.set_muted(True)

    def shortcut_released(self) -> AggregateStatus:
        if not self._shortcut_active:
            return self._last_status
        self._shortcut_active = False
        if self.mode is MuteMode.PUSH_TO_TALK:
            return self.set_muted(True)
        if self.mode is MuteMode.HOLD_TO_MUTE:
            return self.set_muted(False)
        return self._last_status

    def restore_initial_state(self) -> AggregateStatus:
        if not self.restore_on_exit:
            return self.refresh()
        errors: dict[str, str] = {}
        current_devices = {device.id: device for device in self.backend.list_devices()}
        for device_id, initial_state in self._initial_states.items():
            device = current_devices.get(device_id)
            if (
                device is None
                or not device.supports_mute
                or initial_state not in (DeviceState.LIVE, DeviceState.MUTED)
            ):
                continue
            desired_muted = initial_state is DeviceState.MUTED
            try:
                if self.backend.get_device_state(device_id) is not initial_state:
                    self.backend.set_muted(device_id, desired_muted)
                    self.backend.get_device_state(device_id)
            except Exception as error:
                errors[device_id] = str(error)
        self._last_status = self._collect_status(errors)
        return self._last_status

    def _controlled_devices(self) -> tuple[DeviceResult, ...]:
        return self._collect_status().results

    def _collect_status(self, errors: dict[str, str] | None = None) -> AggregateStatus:
        errors = errors or {}
        try:
            devices = self.backend.list_devices()
        except Exception as error:
            return AggregateStatus(DeviceState.UNKNOWN, f"Microphone status unavailable: {error}", ())

        results: list[DeviceResult] = []
        for device in devices:
            if self.excluded_device_ids and device.id in self.excluded_device_ids:
                continue
            if self.selected_device_ids and device.id not in self.selected_device_ids:
                continue
            state = device.state
            detail = ""
            if device.id in errors:
                state = DeviceState.UNKNOWN
                detail = errors[device.id]
            elif not device.supports_mute:
                state = DeviceState.UNSUPPORTED
            else:
                try:
                    state = self.backend.get_device_state(device.id)
                except Exception as error:
                    state = DeviceState.UNKNOWN
                    detail = str(error)
            self._initial_states.setdefault(device.id, state)
            results.append(DeviceResult(device=device, state=state, detail=detail))

        state = self._aggregate_state(results)
        return AggregateStatus(state, self._message(state, results), tuple(results))

    @staticmethod
    def _aggregate_state(results: list[DeviceResult]) -> DeviceState:
        if not results:
            return DeviceState.UNKNOWN
        states = {result.state for result in results}
        if DeviceState.LIVE in states:
            return DeviceState.LIVE
        if DeviceState.UNKNOWN in states:
            return DeviceState.UNKNOWN
        if DeviceState.UNSUPPORTED in states:
            return DeviceState.UNSUPPORTED
        return DeviceState.MUTED

    @staticmethod
    def _message(state: DeviceState, results: list[DeviceResult]) -> str:
        if not results:
            return "No microphones selected"
        if state is DeviceState.LIVE:
            return "Microphone live"
        if state is DeviceState.MUTED:
            return "All selected microphones muted"
        if state is DeviceState.UNSUPPORTED:
            return "Selected microphones cannot be controlled"
        failures = [result for result in results if result.detail]
        if failures:
            return f"Microphone status unknown: {failures[0].detail}"
        return "Microphone status unknown"
