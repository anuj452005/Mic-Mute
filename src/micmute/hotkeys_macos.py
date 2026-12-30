from __future__ import annotations

import ctypes

from micmute.hotkeys import normalize_hotkey


_KEYCODES = {
    "a": 0,
    "s": 1,
    "d": 2,
    "f": 3,
    "h": 4,
    "g": 5,
    "z": 6,
    "x": 7,
    "c": 8,
    "v": 9,
    "b": 11,
    "q": 12,
    "w": 13,
    "e": 14,
    "r": 15,
    "y": 16,
    "t": 17,
    "1": 18,
    "2": 19,
    "3": 20,
    "4": 21,
    "6": 22,
    "5": 23,
    "9": 25,
    "7": 26,
    "8": 28,
    "0": 29,
    "o": 31,
    "u": 32,
    "i": 34,
    "p": 35,
    "l": 37,
    "j": 38,
    "k": 40,
    "n": 45,
    "m": 46,
    "<space>": 49,
    "<tab>": 48,
    "<enter>": 36,
    "<esc>": 53,
    "<backspace>": 51,
    "<delete>": 117,
    "<home>": 115,
    "<end>": 119,
    "<page_up>": 116,
    "<page_down>": 121,
    "<up>": 126,
    "<down>": 125,
    "<left>": 123,
    "<right>": 124,
    **{f"<f{number}>": code for number, code in {
        1: 122,
        2: 120,
        3: 99,
        4: 118,
        5: 96,
        6: 97,
        7: 98,
        8: 100,
        9: 101,
        10: 109,
        11: 103,
        12: 111,
        13: 105,
        14: 107,
        15: 113,
        16: 106,
        17: 64,
        18: 79,
        19: 80,
        20: 90,
    }.items()},
}
_MODIFIERS = {
    "<cmd>": 1 << 8,
    "<shift>": 1 << 9,
    "<alt>": 1 << 11,
    "<ctrl>": 1 << 12,
}


def carbon_chord(chord: str) -> tuple[int, int]:
    parts = normalize_hotkey(chord).split("+")
    key = parts[-1]
    if key not in _KEYCODES:
        raise ValueError(f"{key} is not supported by the macOS global shortcut")
    modifiers = 0
    for part in parts[:-1]:
        modifiers |= _MODIFIERS[part]
    return _KEYCODES[key], modifiers


class CarbonHotkeyListener:
    def __init__(self, chord: str, on_press, on_release, *, api=None) -> None:
        self.chord = chord
        self.on_press = on_press
        self.on_release = on_release
        self.api = api or _CarbonAPI()
        self._handle = None

    @property
    def is_running(self) -> bool:
        return self._handle is not None

    def start(self) -> None:
        if self._handle is not None:
            return
        keycode, modifiers = carbon_chord(self.chord)
        self._handle = self.api.register(
            keycode,
            modifiers,
            self.on_press,
            self.on_release,
        )

    def stop(self) -> None:
        if self._handle is None:
            return
        handle = self._handle
        self._handle = None
        self.api.unregister(handle)


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class _CarbonAPI:
    def __init__(self) -> None:
        self.carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        self._handler_callback = None
        self._handler_ref = None
        self._on_press = None
        self._on_release = None
        self._configure_functions()

    def _configure_functions(self) -> None:
        self.carbon.GetApplicationEventTarget.argtypes = []
        self.carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        self.carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(_EventTypeSpec),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self.carbon.InstallEventHandler.restype = ctypes.c_int32
        self.carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
        self.carbon.RemoveEventHandler.restype = ctypes.c_int32
        self.carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            _EventHotKeyID,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self.carbon.RegisterEventHotKey.restype = ctypes.c_int32
        self.carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        self.carbon.UnregisterEventHotKey.restype = ctypes.c_int32
        self.carbon.GetEventKind.argtypes = [ctypes.c_void_p]
        self.carbon.GetEventKind.restype = ctypes.c_uint32

    def register(self, keycode, modifiers, on_press, on_release):
        self._on_press = on_press
        self._on_release = on_release
        handler_type = ctypes.CFUNCTYPE(
            ctypes.c_int32,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        self._handler_callback = handler_type(self._handle_event)
        specifications = (_EventTypeSpec * 2)(
            _EventTypeSpec(_fourcc("keyb"), 5),
            _EventTypeSpec(_fourcc("keyb"), 6),
        )
        target = self.carbon.GetApplicationEventTarget()
        handler_ref = ctypes.c_void_p()
        status = self.carbon.InstallEventHandler(
            target,
            self._handler_callback,
            2,
            specifications,
            None,
            ctypes.byref(handler_ref),
        )
        self._check(status, "installing the global shortcut handler")
        self._handler_ref = handler_ref

        hotkey_ref = ctypes.c_void_p()
        status = self.carbon.RegisterEventHotKey(
            keycode,
            modifiers,
            _EventHotKeyID(_fourcc("MMte"), 1),
            target,
            0,
            ctypes.byref(hotkey_ref),
        )
        if status != 0:
            self.carbon.RemoveEventHandler(self._handler_ref)
            self._handler_ref = None
            self._handler_callback = None
            self._check(status, "registering the global shortcut")
        return hotkey_ref.value

    def unregister(self, handle) -> None:
        if handle is not None:
            self.carbon.UnregisterEventHotKey(ctypes.c_void_p(handle))
        if self._handler_ref is not None:
            self.carbon.RemoveEventHandler(self._handler_ref)
            self._handler_ref = None
        self._handler_callback = None
        self._on_press = None
        self._on_release = None

    def _handle_event(self, _next_handler, event, _user_data):
        kind = self.carbon.GetEventKind(event)
        if kind == 5 and self._on_press is not None:
            self._on_press()
        elif kind == 6 and self._on_release is not None:
            self._on_release()
        return 0

    @staticmethod
    def _check(status: int, action: str) -> None:
        if status != 0:
            raise RuntimeError(f"Carbon error {status} while {action}")


def _fourcc(value: str) -> int:
    return int.from_bytes(value.encode("ascii"), "big")
