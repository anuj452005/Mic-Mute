from __future__ import annotations

import os

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from micmute.models import AggregateStatus, AudioDevice, DeviceResult, DeviceState, MuteMode
from micmute.settings import AppSettings, SettingsStore
from micmute.ui import DesktopApp, SettingsDialog, StatusIndicator


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    application = QApplication.instance() or QApplication([])
    yield application


def status(state: DeviceState) -> AggregateStatus:
    device = AudioDevice("mic-1", "Desk Mic", True, state is not DeviceState.UNSUPPORTED, state)
    return AggregateStatus(state, state.value, (DeviceResult(device, state),))


@pytest.mark.parametrize(
    ("state", "expected_text"),
    [
        (DeviceState.LIVE, "MIC LIVE"),
        (DeviceState.MUTED, "MIC MUTED"),
        (DeviceState.UNKNOWN, "MIC UNKNOWN"),
        (DeviceState.UNSUPPORTED, "MIC UNSUPPORTED"),
    ],
)
def test_indicator_makes_every_state_visibly_distinct(qapp, state, expected_text) -> None:
    indicator = StatusIndicator()

    indicator.set_status(status(state))

    assert indicator.text() == expected_text
    assert indicator.background_color() != "#000000"


def test_dragging_the_indicator_does_not_toggle_the_microphone(qapp) -> None:
    indicator = StatusIndicator()
    clicks: list[bool] = []
    indicator.clicked.connect(lambda: clicks.append(True))

    indicator.mousePressEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(10, 10),
            QPointF(100, 100),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    indicator.mouseMoveEvent(
        QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(60, 60),
            QPointF(200, 200),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    indicator.mouseReleaseEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            QPointF(60, 60),
            QPointF(200, 200),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )

    assert clicks == []


def test_settings_dialog_returns_updated_shortcut_mode_and_device_selection(qapp) -> None:
    devices = [
        AudioDevice("mic-1", "Desk Mic", True, True, DeviceState.LIVE),
        AudioDevice("mic-2", "Headset", False, True, DeviceState.LIVE),
    ]
    dialog = SettingsDialog(
        AppSettings(selected_device_ids=frozenset({"mic-1"})),
        devices,
    )

    dialog.hotkey_input.setText("cmd+shift+k")
    dialog.mode_input.setCurrentIndex(dialog.mode_input.findData(MuteMode.HOLD_TO_MUTE.value))
    dialog.device_checks["mic-2"].setChecked(True)
    dialog.audio_cues_input.setChecked(True)

    updated = dialog.values()
    assert updated.hotkey == "<cmd>+<shift>+k"
    assert updated.mode is MuteMode.HOLD_TO_MUTE
    assert updated.selected_device_ids == frozenset({"mic-1", "mic-2"})
    assert updated.audio_cues is True


def test_macos_uses_native_menu_bar_instead_of_floating_indicator(qapp, tmp_path) -> None:
    class Backend:
        def list_devices(self):
            return [AudioDevice("mic-1", "Desk Mic", True, True, DeviceState.LIVE)]

        def get_device_state(self, device_id):
            return DeviceState.LIVE

        def set_muted(self, device_id, muted):
            return DeviceState.MUTED if muted else DeviceState.LIVE

    class NativeMenu:
        def __init__(self):
            self.shown = False
            self.status = None

        def show(self):
            self.shown = True

        def set_status(self, status, tooltip):
            self.status = status

        def hide(self):
            self.shown = False

    native = NativeMenu()
    desktop = DesktopApp(
        qapp,
        Backend(),
        AppSettings(restore_on_exit=False, show_indicator=True),
        SettingsStore(tmp_path / "settings.json"),
        start_hotkeys=False,
        platform_name="darwin",
        status_item_factory=lambda toggle, settings, quit_callback: native,
    )

    desktop.start()

    assert native.shown is True
    assert native.status.state is DeviceState.LIVE
    assert desktop.indicator.isVisible() is False
    desktop.shutdown()


def test_stale_saved_microphone_falls_back_to_current_default(qapp, tmp_path) -> None:
    class Backend:
        def list_devices(self):
            return [AudioDevice("built-in", "Built-in Mic", True, True, DeviceState.LIVE)]

        def get_device_state(self, device_id):
            return DeviceState.LIVE

        def set_muted(self, device_id, muted):
            return DeviceState.MUTED if muted else DeviceState.LIVE

    class NativeMenu:
        def show(self):
            pass

        def set_status(self, status, tooltip):
            pass

        def hide(self):
            pass

    desktop = DesktopApp(
        qapp,
        Backend(),
        AppSettings(
            selected_device_ids=frozenset({"disconnected-headset"}),
            restore_on_exit=False,
        ),
        SettingsStore(tmp_path / "settings.json"),
        start_hotkeys=False,
        platform_name="darwin",
        status_item_factory=lambda toggle, settings, quit_callback: NativeMenu(),
    )

    desktop.start()

    assert desktop.settings.selected_device_ids == frozenset({"built-in"})
    assert desktop.status.state is DeviceState.LIVE
    desktop.shutdown()


def test_applying_settings_updates_login_item_and_persists_configuration(qapp, tmp_path) -> None:
    class Backend:
        def list_devices(self):
            return [AudioDevice("mic-1", "Desk Mic", True, True, DeviceState.LIVE)]

        def get_device_state(self, device_id):
            return DeviceState.LIVE

        def set_muted(self, device_id, muted):
            raise AssertionError("Applying settings must not mute a device")

    class LoginItems:
        def __init__(self):
            self.enabled = []

        def set_enabled(self, enabled):
            self.enabled.append(enabled)

    login_items = LoginItems()
    store = SettingsStore(tmp_path / "settings.json")
    desktop = DesktopApp(
        qapp,
        Backend(),
        AppSettings(restore_on_exit=False),
        store,
        start_hotkeys=False,
        autostart_manager=login_items,
    )
    updated = AppSettings(restore_on_exit=False, start_at_login=True)

    desktop.apply_settings(updated)

    assert login_items.enabled == [True]
    assert store.load().start_at_login is True
    assert desktop.settings == updated
