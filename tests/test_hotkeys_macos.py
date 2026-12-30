from __future__ import annotations

import pytest

from micmute.hotkeys_macos import CarbonHotkeyListener, carbon_chord


@pytest.mark.parametrize(
    ("chord", "keycode", "modifiers"),
    [
        ("<ctrl>+<alt>+m", 46, (1 << 12) | (1 << 11)),
        ("<cmd>+<shift>+k", 40, (1 << 8) | (1 << 9)),
        ("<alt>+<space>", 49, 1 << 11),
        ("<ctrl>+<f5>", 96, 1 << 12),
    ],
)
def test_carbon_chord_uses_macos_virtual_keycodes_and_modifier_masks(
    chord: str,
    keycode: int,
    modifiers: int,
) -> None:
    assert carbon_chord(chord) == (keycode, modifiers)


class FakeCarbonAPI:
    def __init__(self) -> None:
        self.registrations = []
        self.unregistered = []
        self.press_callback = None
        self.release_callback = None

    def register(self, keycode, modifiers, on_press, on_release):
        self.registrations.append((keycode, modifiers))
        self.press_callback = on_press
        self.release_callback = on_release
        return "hotkey-handle"

    def unregister(self, handle) -> None:
        self.unregistered.append(handle)


def test_carbon_listener_registers_forwards_and_unregisters() -> None:
    api = FakeCarbonAPI()
    events: list[str] = []
    listener = CarbonHotkeyListener(
        "<ctrl>+<alt>+m",
        lambda: events.append("press"),
        lambda: events.append("release"),
        api=api,
    )

    listener.start()
    listener.start()
    api.press_callback()
    api.release_callback()
    listener.stop()
    listener.stop()

    assert api.registrations == [(46, (1 << 12) | (1 << 11))]
    assert events == ["press", "release"]
    assert api.unregistered == ["hotkey-handle"]


def test_registration_failure_does_not_leave_a_running_listener() -> None:
    class BrokenAPI(FakeCarbonAPI):
        def register(self, keycode, modifiers, on_press, on_release):
            raise RuntimeError("hotkey already registered")

    listener = CarbonHotkeyListener("<ctrl>+m", lambda: None, lambda: None, api=BrokenAPI())

    with pytest.raises(RuntimeError, match="already registered"):
        listener.start()
    assert listener.is_running is False
