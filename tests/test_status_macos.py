from __future__ import annotations

import sys

import pytest

from micmute.models import AggregateStatus, DeviceState
from micmute.status_macos import MacMenuBar, _CocoaStatusItem, status_presentation


@pytest.mark.parametrize(
    ("state", "title", "symbol"),
    [
        (DeviceState.LIVE, "LIVE", "mic.fill"),
        (DeviceState.MUTED, "MUTED", "mic.slash.fill"),
        (DeviceState.UNKNOWN, "UNKNOWN", "questionmark"),
        (DeviceState.UNSUPPORTED, "UNSUPPORTED", "exclamationmark.triangle.fill"),
    ],
)
def test_menu_bar_presentation_is_clear_for_every_state(
    state: DeviceState,
    title: str,
    symbol: str,
) -> None:
    presentation = status_presentation(state)

    assert presentation.title == title
    assert presentation.symbol == symbol
    assert presentation.accessibility_label


class FakeNativeStatusItem:
    def __init__(self) -> None:
        self.callbacks = None
        self.updates: list[tuple[str, str, str]] = []
        self.visible = False

    def show(self, callbacks) -> None:
        self.callbacks = callbacks
        self.visible = True

    def set_status(self, presentation, tooltip: str) -> None:
        self.updates.append((presentation.title, presentation.symbol, tooltip))

    def hide(self) -> None:
        self.visible = False


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires AppKit")
def test_native_item_is_icon_only_and_menu_contains_text_status() -> None:
    native = _CocoaStatusItem()
    try:
        native.show({"toggle": lambda: None, "settings": lambda: None, "quit": lambda: None})
        button = native._status_item.button()

        assert button.title() == ""
        assert button.image().isValid()
        assert native._menu.itemAtIndex_(0).title() == "UNKNOWN"
        assert native._menu.itemAtIndex_(0).isEnabled() is False

        native.set_status(status_presentation(DeviceState.MUTED), "test")
        assert button.title() == ""
        assert native._menu.itemAtIndex_(0).title() == "MUTED"
    finally:
        native.hide()


def test_native_menu_preserves_existing_toggle_settings_and_quit_actions() -> None:
    calls: list[str] = []
    native = FakeNativeStatusItem()
    menu = MacMenuBar(
        on_toggle=lambda: calls.append("toggle"),
        on_settings=lambda: calls.append("settings"),
        on_quit=lambda: calls.append("quit"),
        native=native,
    )

    menu.show()
    native.callbacks["toggle"]()
    native.callbacks["settings"]()
    native.callbacks["quit"]()

    assert calls == ["toggle", "settings", "quit"]
    assert native.visible is True


def test_status_and_tooltip_update_without_recreating_the_menu_item() -> None:
    native = FakeNativeStatusItem()
    menu = MacMenuBar(lambda: None, lambda: None, lambda: None, native=native)
    menu.show()

    menu.set_status(AggregateStatus(DeviceState.MUTED, "All microphones muted", ()), "Shortcut ready")
    menu.set_status(AggregateStatus(DeviceState.LIVE, "Microphone live", ()), "Shortcut ready")

    assert native.updates == [
        ("MUTED", "mic.slash.fill", "Shortcut ready"),
        ("LIVE", "mic.fill", "Shortcut ready"),
    ]

    menu.hide()
    assert native.visible is False
