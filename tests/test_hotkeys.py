from __future__ import annotations

import pytest
from pynput.keyboard import Key, KeyCode

from micmute.hotkeys import GlobalHotkeyListener, normalize_hotkey


@pytest.mark.parametrize(
    ("entered", "expected"),
    [
        ("Control+Alt+M", "<ctrl>+<alt>+m"),
        ("<ctrl>+<alt>+m", "<ctrl>+<alt>+m"),
        ("cmd+shift+K", "<cmd>+<shift>+k"),
        ("option+space", "<alt>+<space>"),
    ],
)
def test_normalize_hotkey_returns_canonical_chord(entered: str, expected: str) -> None:
    assert normalize_hotkey(entered) == expected


@pytest.mark.parametrize("entered", ["", "ctrl+alt", "m", "ctrl+ctrl+m", "ctrl+"])
def test_unsafe_or_invalid_chords_are_rejected(entered: str) -> None:
    with pytest.raises(ValueError):
        normalize_hotkey(entered)


class FakeListener:
    def __init__(self, on_press, on_release) -> None:
        self.on_press = on_press
        self.on_release = on_release
        self.started = False
        self.stopped = False
        self.joined = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def join(self, timeout: float) -> None:
        self.joined = True

    @staticmethod
    def canonical(key):
        return key


def test_global_hotkey_produces_one_press_and_release_cycle() -> None:
    created: list[FakeListener] = []
    events: list[str] = []

    def factory(on_press, on_release):
        listener = FakeListener(on_press, on_release)
        created.append(listener)
        return listener

    listener = GlobalHotkeyListener(
        "<ctrl>+<alt>+m",
        lambda: events.append("press"),
        lambda: events.append("release"),
        listener_factory=factory,
    )
    listener.start()
    fake = created[0]
    assert fake.started is True

    for key in (Key.ctrl, Key.alt, KeyCode.from_char("m")):
        fake.on_press(key)
    fake.on_press(KeyCode.from_char("m"))
    fake.on_release(KeyCode.from_char("m"))

    assert events == ["press", "release"]

    listener.stop()
    assert fake.stopped is True
    assert fake.joined is True


def test_unrelated_key_release_does_not_finish_an_active_shortcut() -> None:
    events: list[str] = []
    created: list[FakeListener] = []
    listener = GlobalHotkeyListener(
        "<ctrl>+m",
        lambda: events.append("press"),
        lambda: events.append("release"),
        listener_factory=lambda on_press, on_release: created.append(FakeListener(on_press, on_release)) or created[-1],
    )
    listener.start()
    fake = created[0]
    fake.on_press(Key.ctrl)
    fake.on_press(KeyCode.from_char("m"))

    fake.on_release(KeyCode.from_char("x"))
    assert events == ["press"]

    fake.on_release(Key.ctrl)
    assert events == ["press", "release"]


def test_start_and_stop_are_idempotent() -> None:
    created: list[FakeListener] = []
    listener = GlobalHotkeyListener(
        "<ctrl>+m",
        lambda: None,
        lambda: None,
        listener_factory=lambda on_press, on_release: created.append(FakeListener(on_press, on_release)) or created[-1],
    )

    listener.start()
    listener.start()
    listener.stop()
    listener.stop()

    assert len(created) == 1
    assert created[0].stopped is True
