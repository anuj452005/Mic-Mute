from __future__ import annotations

import pytest

from micmute.audio.base import AudioBackend
from micmute.controller import MuteController
from micmute.models import AudioDevice, DeviceState, MuteMode


class FakeBackend(AudioBackend):
    def __init__(self, devices: list[AudioDevice]) -> None:
        self.states = {device.id: device.state for device in devices}
        self.devices = {device.id: device for device in devices}
        self.fail_reads: set[str] = set()
        self.fail_writes: set[str] = set()
        self.ignore_writes = False
        self.writes: list[tuple[str, bool]] = []

    def list_devices(self) -> list[AudioDevice]:
        return [
            AudioDevice(
                id=device.id,
                name=device.name,
                is_default=device.is_default,
                supports_mute=device.supports_mute,
                state=self.states[device.id],
            )
            for device in self.devices.values()
        ]

    def get_device_state(self, device_id: str) -> DeviceState:
        if device_id in self.fail_reads:
            raise RuntimeError("read failed")
        return self.states[device_id]

    def set_muted(self, device_id: str, muted: bool) -> DeviceState:
        if device_id in self.fail_writes:
            raise RuntimeError("write failed")
        self.writes.append((device_id, muted))
        if not self.ignore_writes:
            self.states[device_id] = DeviceState.MUTED if muted else DeviceState.LIVE
        return self.states[device_id]


def device(
    device_id: str = "mic-1",
    *,
    state: DeviceState = DeviceState.LIVE,
    supports_mute: bool = True,
    is_default: bool = False,
) -> AudioDevice:
    return AudioDevice(
        id=device_id,
        name=f"Microphone {device_id}",
        is_default=is_default,
        supports_mute=supports_mute,
        state=state,
    )


def controller_for(*devices: AudioDevice, **kwargs) -> tuple[MuteController, FakeBackend]:
    backend = FakeBackend(list(devices))
    return MuteController(backend, **kwargs), backend


def test_no_controlled_devices_is_unknown() -> None:
    controller, _ = controller_for()

    status = controller.refresh()

    assert status.state is DeviceState.UNKNOWN
    assert status.results == ()


def test_any_live_device_makes_aggregate_live_even_if_another_is_muted() -> None:
    controller, _ = controller_for(
        device("one", state=DeviceState.MUTED),
        device("two", state=DeviceState.LIVE),
    )

    assert controller.refresh().state is DeviceState.LIVE


def test_all_controlled_devices_must_be_muted_for_muted_status() -> None:
    controller, _ = controller_for(
        device("one", state=DeviceState.MUTED),
        device("two", state=DeviceState.MUTED),
    )

    assert controller.refresh().state is DeviceState.MUTED


def test_unknown_state_is_not_hidden_by_an_unsupported_device() -> None:
    controller, _ = controller_for(
        device("one", state=DeviceState.UNKNOWN),
        device("two", state=DeviceState.UNSUPPORTED, supports_mute=False),
    )

    assert controller.refresh().state is DeviceState.UNKNOWN


def test_selection_and_exclusions_choose_controlled_devices() -> None:
    controller, backend = controller_for(
        device("one"),
        device("two"),
        device("three"),
        selected_device_ids={"one", "two", "three"},
        excluded_device_ids={"two"},
    )

    status = controller.refresh()
    controller.set_muted(True)

    assert [result.device.id for result in status.results] == ["one", "three"]
    assert backend.writes == [("one", True), ("three", True)]


def test_mute_is_verified_instead_of_trusting_a_successful_write() -> None:
    controller, backend = controller_for(device())
    backend.ignore_writes = True

    status = controller.set_muted(True)

    assert status.state is DeviceState.LIVE
    assert backend.writes == [("mic-1", True)]


def test_unsupported_device_is_not_written_or_reported_as_muted() -> None:
    controller, backend = controller_for(
        device(state=DeviceState.UNSUPPORTED, supports_mute=False)
    )

    status = controller.set_muted(True)

    assert status.state is DeviceState.UNSUPPORTED
    assert backend.writes == []


def test_partial_write_failure_cannot_be_reported_as_muted() -> None:
    controller, backend = controller_for(device("one"), device("two"))
    backend.fail_writes.add("one")

    status = controller.set_muted(True)

    assert status.state is DeviceState.UNKNOWN
    assert backend.states["two"] is DeviceState.MUTED


@pytest.mark.parametrize(
    ("initial", "expected"),
    [(DeviceState.LIVE, DeviceState.MUTED), (DeviceState.MUTED, DeviceState.LIVE)],
)
def test_toggle_switches_between_live_and_muted(initial: DeviceState, expected: DeviceState) -> None:
    controller, _ = controller_for(device(state=initial))

    assert controller.toggle().state is expected


def test_toggle_does_not_unmute_an_unknown_device() -> None:
    controller, backend = controller_for(device(state=DeviceState.UNKNOWN))

    status = controller.toggle()

    assert status.state is DeviceState.UNKNOWN
    assert backend.writes == []


def test_push_to_talk_ignores_key_repeat_and_mutes_on_release() -> None:
    controller, backend = controller_for(device(state=DeviceState.MUTED))
    controller.set_mode(MuteMode.PUSH_TO_TALK)

    controller.shortcut_pressed()
    controller.shortcut_pressed()
    assert backend.writes == [("mic-1", False)]

    controller.shortcut_released()

    assert backend.writes == [("mic-1", False), ("mic-1", True)]


def test_hold_to_mute_mutes_while_held_and_restores_live_on_release() -> None:
    controller, backend = controller_for(device())
    controller.set_mode(MuteMode.HOLD_TO_MUTE)

    controller.shortcut_pressed()
    assert backend.writes == [("mic-1", True)]

    controller.shortcut_released()
    assert backend.writes == [("mic-1", True), ("mic-1", False)]


def test_release_without_a_press_does_not_change_devices() -> None:
    controller, backend = controller_for(device())
    controller.set_mode(MuteMode.PUSH_TO_TALK)

    controller.shortcut_released()

    assert backend.writes == []


def test_refresh_reconciles_external_device_changes() -> None:
    controller, backend = controller_for(device(state=DeviceState.MUTED))
    assert controller.refresh().state is DeviceState.MUTED

    backend.states["mic-1"] = DeviceState.LIVE

    assert controller.refresh().state is DeviceState.LIVE


def test_restore_initial_state_restores_each_original_controllable_state() -> None:
    controller, backend = controller_for(
        device("one", state=DeviceState.LIVE),
        device("two", state=DeviceState.MUTED),
        restore_on_exit=True,
    )
    controller.refresh()
    controller.set_muted(True)

    controller.restore_initial_state()

    assert backend.states == {"one": DeviceState.LIVE, "two": DeviceState.MUTED}
    assert ("one", False) in backend.writes
    assert backend.writes.count(("two", True)) == 1


def test_restore_is_a_noop_when_disabled() -> None:
    controller, backend = controller_for(device(), restore_on_exit=False)
    controller.refresh()
    controller.set_muted(True)
    backend.writes.clear()

    controller.restore_initial_state()

    assert backend.writes == []
