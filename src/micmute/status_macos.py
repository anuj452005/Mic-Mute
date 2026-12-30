from __future__ import annotations

from dataclasses import dataclass

from micmute.models import AggregateStatus, DeviceState


@dataclass(frozen=True, slots=True)
class StatusPresentation:
    title: str
    symbol: str
    accessibility_label: str


_PRESENTATIONS = {
    DeviceState.LIVE: StatusPresentation("LIVE", "mic.fill", "Microphone live"),
    DeviceState.MUTED: StatusPresentation("MUTED", "mic.slash.fill", "Microphone muted"),
    DeviceState.UNKNOWN: StatusPresentation(
        "UNKNOWN", "questionmark", "Microphone status unknown"
    ),
    DeviceState.UNSUPPORTED: StatusPresentation(
        "UNSUPPORTED", "exclamationmark.triangle.fill", "Microphone unsupported"
    ),
}


def status_presentation(state: DeviceState) -> StatusPresentation:
    return _PRESENTATIONS[state]


class MacMenuBar:
    def __init__(self, on_toggle, on_settings, on_quit, *, native=None) -> None:
        self.callbacks = {
            "toggle": on_toggle,
            "settings": on_settings,
            "quit": on_quit,
        }
        self.native = native or _CocoaStatusItem()

    def show(self) -> None:
        self.native.show(self.callbacks)

    def set_status(self, status: AggregateStatus, tooltip: str) -> None:
        self.native.set_status(status_presentation(status.state), tooltip)

    def hide(self) -> None:
        self.native.hide()


_MENU_DELEGATE_CLASS = None


def _menu_delegate_class():
    global _MENU_DELEGATE_CLASS
    if _MENU_DELEGATE_CLASS is not None:
        return _MENU_DELEGATE_CLASS
    from Cocoa import NSObject

    class MenuDelegate(NSObject):
        def initWithCallbacks_(self, actions):
            self = self.init()
            if self is not None:
                self.actions = actions
            return self

        def toggleMicrophone_(self, _sender):
            self.actions["toggle"]()

        def openSettings_(self, _sender):
            self.actions["settings"]()

        def quitMicMute_(self, _sender):
            self.actions["quit"]()

    _MENU_DELEGATE_CLASS = MenuDelegate
    return _MENU_DELEGATE_CLASS


class _CocoaStatusItem:
    def __init__(self) -> None:
        self._status_item = None
        self._delegate = None
        self._menu = None
        self._status_menu_item = None

    def show(self, callbacks) -> None:
        if self._status_item is not None:
            return
        from Cocoa import (
            NSImage,
            NSMenu,
            NSMenuItem,
            NSSquareStatusItemLength,
            NSStatusBar,
        )

        delegate_class = _menu_delegate_class()
        self._delegate = delegate_class.alloc().initWithCallbacks_(callbacks)
        self._status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(
            NSSquareStatusItemLength
        )
        button = self._status_item.button()
        button.setTitle_("")
        image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "questionmark", "Microphone status unknown"
        )
        image.setTemplate_(True)
        button.setImage_(image)

        self._menu = NSMenu.alloc().init()
        self._status_menu_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "UNKNOWN", None, ""
        )
        self._status_menu_item.setEnabled_(False)
        self._menu.addItem_(self._status_menu_item)
        self._menu.addItem_(NSMenuItem.separatorItem())
        for title, action, selector in (
            ("Toggle microphone", "toggle", "toggleMicrophone:"),
            ("Settings…", "settings", "openSettings:"),
            ("Quit Mic Mute", "quit", "quitMicMute:"),
        ):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, selector, "")
            item.setTarget_(self._delegate)
            self._menu.addItem_(item)
        self._status_item.setMenu_(self._menu)

    def set_status(self, presentation: StatusPresentation, tooltip: str) -> None:
        if self._status_item is None:
            return
        from Cocoa import NSImage

        button = self._status_item.button()
        button.setTitle_("")
        self._status_menu_item.setTitle_(presentation.title)
        image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            presentation.symbol,
            presentation.accessibility_label,
        )
        image.setTemplate_(True)
        button.setImage_(image)
        button.setToolTip_(tooltip)
        button.setAccessibilityLabel_(presentation.accessibility_label)

    def hide(self) -> None:
        if self._status_item is None:
            return
        from Cocoa import NSStatusBar

        NSStatusBar.systemStatusBar().removeStatusItem_(self._status_item)
        self._status_item = None
        self._menu = None
        self._status_menu_item = None
        self._delegate = None
