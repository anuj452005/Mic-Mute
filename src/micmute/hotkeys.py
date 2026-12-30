from __future__ import annotations

import sys
from collections.abc import Callable


_MODIFIERS = {
    "ctrl": "<ctrl>",
    "control": "<ctrl>",
    "alt": "<alt>",
    "option": "<alt>",
    "shift": "<shift>",
    "cmd": "<cmd>",
    "command": "<cmd>",
    "win": "<cmd>",
    "super": "<cmd>",
}
_SPECIAL_KEYS = {
    "space",
    "tab",
    "enter",
    "esc",
    "backspace",
    "delete",
    "home",
    "end",
    "page_up",
    "page_down",
    "up",
    "down",
    "left",
    "right",
    *(f"f{number}" for number in range(1, 25)),
}
_MODIFIER_ORDER = ("<ctrl>", "<alt>", "<cmd>", "<shift>")


def normalize_hotkey(entered: str) -> str:
    if not entered or not entered.strip():
        raise ValueError("A shortcut is required")
    raw_parts = entered.strip().lower().split("+")
    parts: list[str] = []
    for raw_part in raw_parts:
        part = raw_part.strip()
        if part.startswith("<") and part.endswith(">"):
            part = part[1:-1]
        if not part:
            raise ValueError(f"Invalid shortcut: {entered!r}")
        if part in _MODIFIERS:
            canonical = _MODIFIERS[part]
        elif part in _SPECIAL_KEYS:
            canonical = f"<{part}>"
        elif len(part) == 1:
            canonical = part
        else:
            raise ValueError(f"Unknown key: {part!r}")
        if canonical in parts:
            raise ValueError(f"Duplicate key in shortcut: {entered!r}")
        parts.append(canonical)

    modifiers = [part for part in parts if part in _MODIFIER_ORDER]
    keys = [part for part in parts if part not in _MODIFIER_ORDER]
    if not modifiers:
        raise ValueError("The shortcut needs Ctrl, Alt, Shift, or Command")
    if len(keys) != 1:
        raise ValueError("The shortcut needs exactly one non-modifier key")
    ordered_modifiers = [modifier for modifier in _MODIFIER_ORDER if modifier in modifiers]
    return "+".join([*ordered_modifiers, keys[0]])


def create_hotkey_listener(
    chord: str,
    on_press: Callable[[], None],
    on_release: Callable[[], None],
):
    if sys.platform == "darwin":
        from micmute.hotkeys_macos import CarbonHotkeyListener

        return CarbonHotkeyListener(chord, on_press, on_release)
    return GlobalHotkeyListener(chord, on_press, on_release)


class GlobalHotkeyListener:
    def __init__(
        self,
        chord: str,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
        *,
        listener_factory=None,
    ) -> None:
        self.chord = normalize_hotkey(chord)
        self.on_press = on_press
        self.on_release = on_release
        self.listener_factory = listener_factory
        self._listener = None
        self._hotkey = None
        self._parsed_keys = set()
        self._active = False

    @property
    def is_running(self) -> bool:
        return self._listener is not None

    def start(self) -> None:
        if self._listener is not None:
            return
        if self.listener_factory is None:
            from pynput import keyboard

            hotkey = keyboard.HotKey.parse(self.chord)
            self._parsed_keys = set(hotkey)
            self._hotkey = keyboard.HotKey(hotkey, self._activated)
            self.listener_factory = keyboard.Listener
        else:
            from pynput import keyboard

            hotkey = keyboard.HotKey.parse(self.chord)
            self._parsed_keys = set(hotkey)
            self._hotkey = keyboard.HotKey(hotkey, self._activated)
        self._listener = self.listener_factory(
            on_press=self._handle_press,
            on_release=self._handle_release,
        )
        self._listener.start()

    def stop(self) -> None:
        listener = self._listener
        self._listener = None
        self._active = False
        if listener is None:
            return
        listener.stop()
        listener.join(timeout=2)

    def _activated(self) -> None:
        if self._active:
            return
        self._active = True
        self.on_press()

    def _handle_press(self, key) -> None:
        canonical = self._listener.canonical(key)
        self._hotkey.press(canonical)

    def _handle_release(self, key) -> None:
        canonical = self._listener.canonical(key)
        self._hotkey.release(canonical)
        if self._active and canonical in self._parsed_keys:
            self._active = False
            self.on_release()
