from __future__ import annotations

import sys
from dataclasses import replace

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from micmute.audio.base import AudioBackend
from micmute.autostart import AutoStartError, create_autostart_manager
from micmute.controller import MuteController
from micmute.hotkeys import GlobalHotkeyListener, create_hotkey_listener, normalize_hotkey
from micmute.models import AggregateStatus, AudioDevice, DeviceState, MuteMode
from micmute.settings import AppSettings, SettingsStore


_COLORS = {
    DeviceState.LIVE: "#b3261e",
    DeviceState.MUTED: "#177245",
    DeviceState.UNKNOWN: "#5f6368",
    DeviceState.UNSUPPORTED: "#8a5a00",
}


def _icon(state: DeviceState) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(_COLORS[state]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(3, 3, 58, 58)
    painter.setPen(QColor("white"))
    font = painter.font()
    font.setBold(True)
    font.setPointSize(24)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "M")
    painter.end()
    return QIcon(pixmap)


class StatusIndicator(QWidget):
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(190, 46)
        self._background_color = _COLORS[DeviceState.UNKNOWN]
        self._press_position = None
        self._dragged = False
        self.label = QLabel("MIC UNKNOWN", self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("color: white; font-weight: 700; font-size: 14px;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.addWidget(self.label)
        self.set_status(AggregateStatus(DeviceState.UNKNOWN, "Microphone status unknown", ()))
        self.move(40, 40)

    def text(self) -> str:
        return self.label.text()

    def background_color(self) -> str:
        return self._background_color

    def set_status(self, status: AggregateStatus) -> None:
        self._background_color = _COLORS[status.state]
        self.label.setText(f"MIC {status.state.value.upper()}")
        self.setToolTip(status.message)
        self.setStyleSheet(
            f"StatusIndicator {{ background: {self._background_color}; border-radius: 8px; }}"
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.globalPosition().toPoint()
            self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._press_position is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._press_position
            if delta.manhattanLength() > 4:
                self._dragged = True
                self.move(self.pos() + delta)
                self._press_position = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._press_position is not None:
            distance = (event.globalPosition().toPoint() - self._press_position).manhattanLength()
            if distance <= 4 and not self._dragged:
                self.clicked.emit()
            self._press_position = None
            self._dragged = False
        super().mouseReleaseEvent(event)


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings: AppSettings,
        devices: list[AudioDevice],
        parent=None,
        *,
        show_floating_option: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mic Mute Settings")
        self.settings = settings
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.hotkey_input = QLineEdit(settings.hotkey)
        self.hotkey_input.setPlaceholderText("<ctrl>+<alt>+m")
        form.addRow("Global shortcut", self.hotkey_input)
        self.mode_input = QComboBox()
        for label, mode in (
            ("Toggle mute", MuteMode.TOGGLE),
            ("Push to talk", MuteMode.PUSH_TO_TALK),
            ("Hold to mute", MuteMode.HOLD_TO_MUTE),
        ):
            self.mode_input.addItem(label, mode.value)
        self.mode_input.setCurrentIndex(self.mode_input.findData(settings.mode.value))
        form.addRow("Shortcut mode", self.mode_input)
        layout.addLayout(form)

        device_group = QGroupBox("Microphones to control")
        device_layout = QVBoxLayout(device_group)
        self.device_checks: dict[str, QCheckBox] = {}
        default_selected = next(
            (device.id for device in devices if device.is_default and device.supports_mute),
            None,
        )
        for device in devices:
            selected = (
                device.id in settings.selected_device_ids
                if settings.selected_device_ids
                else device.id == default_selected
            )
            check = QCheckBox(device.name + ("" if device.supports_mute else " — unsupported"))
            check.setChecked(selected and device.supports_mute)
            check.setEnabled(device.supports_mute)
            self.device_checks[device.id] = check
            device_layout.addWidget(check)
        layout.addWidget(device_group)

        self.restore_input = QCheckBox("Restore microphone states when quitting")
        self.restore_input.setChecked(settings.restore_on_exit)
        self.audio_cues_input = QCheckBox("Play sounds after shortcut changes")
        self.audio_cues_input.setChecked(settings.audio_cues)
        self.indicator_input = QCheckBox("Show floating status indicator")
        self.indicator_input.setChecked(settings.show_indicator)
        self.indicator_input.setVisible(show_floating_option)
        self.login_input = QCheckBox("Start at login")
        self.login_input.setChecked(settings.start_at_login)
        for check in (self.restore_input, self.audio_cues_input, self.indicator_input, self.login_input):
            layout.addWidget(check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> AppSettings:
        return replace(
            self.settings,
            hotkey=normalize_hotkey(self.hotkey_input.text()),
            mode=MuteMode(self.mode_input.currentData()),
            selected_device_ids=frozenset(
                device_id for device_id, check in self.device_checks.items() if check.isChecked()
            ),
            excluded_device_ids=frozenset(
                device_id for device_id, check in self.device_checks.items() if not check.isChecked()
            ),
            restore_on_exit=self.restore_input.isChecked(),
            audio_cues=self.audio_cues_input.isChecked(),
            show_indicator=self.indicator_input.isChecked(),
            start_at_login=self.login_input.isChecked(),
        )

    def accept(self) -> None:
        try:
            self.values()
        except ValueError as error:
            QMessageBox.warning(self, "Invalid shortcut", str(error))
            return
        super().accept()


class DesktopApp(QObject):
    hotkey_pressed = Signal()
    hotkey_released = Signal()

    def __init__(
        self,
        application: QApplication,
        backend: AudioBackend,
        settings: AppSettings,
        settings_store: SettingsStore,
        *,
        start_hotkeys: bool = True,
        autostart_manager=None,
        platform_name: str = sys.platform,
        status_item_factory=None,
    ) -> None:
        super().__init__()
        self.application = application
        self.backend = backend
        self.settings = settings
        self.settings_store = settings_store
        self.controller = MuteController(
            backend,
            selected_device_ids=settings.selected_device_ids,
            excluded_device_ids=settings.excluded_device_ids,
            restore_on_exit=settings.restore_on_exit,
        )
        self.controller.set_mode(settings.mode)
        self.start_hotkeys = start_hotkeys
        self.platform_name = platform_name
        self.status_item_factory = status_item_factory
        self.status_item = None
        self.autostart_manager = autostart_manager or create_autostart_manager()
        self.hotkey_listener: GlobalHotkeyListener | None = None
        self.hotkey_error = ""
        self.closed = False
        self.status = AggregateStatus(DeviceState.UNKNOWN, "Microphone status unknown", ())
        self.indicator = StatusIndicator()
        self.indicator.clicked.connect(self.toggle)
        self.tray: QSystemTrayIcon | None = None
        self.toggle_action: QAction | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.poll)
        self.hotkey_pressed.connect(self._hotkey_press)
        self.hotkey_released.connect(self._hotkey_release)
        self.application.setQuitOnLastWindowClosed(False)
        self.application.aboutToQuit.connect(self.shutdown)

    def run(self, *, smoke: bool = False) -> int:
        self.start()
        if smoke:
            QTimer.singleShot(150, self.application.quit)
        return self.application.exec()

    def start(self) -> None:
        self.status = self.controller.refresh()
        if not self.settings.selected_device_ids or not self.status.results:
            candidates = (
                [result.device for result in self.status.results]
                if self.status.results
                else self.backend.list_devices()
            )
            default = next(
                (device for device in candidates if device.is_default and device.supports_mute),
                None,
            )
            if default is not None:
                self.settings = replace(self.settings, selected_device_ids=frozenset({default.id}))
                self.controller.set_device_selection(
                    selected_device_ids=self.settings.selected_device_ids,
                    excluded_device_ids=self.settings.excluded_device_ids,
                )
                self.status = self.controller.refresh()
        self._create_tray()
        self.indicator.setVisible(self._should_show_floating_indicator())
        self._update_ui()
        self.timer.start()
        if self.start_hotkeys:
            self._start_hotkey_listener()

    def _create_tray(self) -> None:
        if self.platform_name == "darwin":
            factory = self.status_item_factory
            if factory is None:
                from micmute.status_macos import MacMenuBar

                factory = MacMenuBar
            self.status_item = factory(self.toggle, self.open_settings, self.application.quit)
            self.status_item.show()
            return
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(_icon(self.status.state), self)
        menu = QMenu()
        self.toggle_action = menu.addAction("Toggle microphone")
        self.toggle_action.triggered.connect(self.toggle)
        settings_action = menu.addAction("Settings…")
        settings_action.triggered.connect(self.open_settings)
        menu.addSeparator()
        quit_action = menu.addAction("Quit Mic Mute")
        quit_action.triggered.connect(self.application.quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _start_hotkey_listener(self) -> None:
        try:
            self.hotkey_listener = create_hotkey_listener(
                self.settings.hotkey,
                self.hotkey_pressed.emit,
                self.hotkey_released.emit,
            )
            self.hotkey_listener.start()
            self.hotkey_error = ""
        except Exception as error:
            self.hotkey_listener = None
            self.hotkey_error = f"Global shortcut unavailable: {error}"
        self._update_ui()

    def toggle(self) -> None:
        self._change_status(self.controller.toggle)

    def _hotkey_press(self) -> None:
        self._change_status(self.controller.shortcut_pressed)

    def _hotkey_release(self) -> None:
        self._change_status(self.controller.shortcut_released)

    def _change_status(self, operation) -> None:
        previous = self.status.state
        self.status = operation()
        if self.settings.audio_cues and self.status.state != previous:
            QApplication.beep()
        self._update_ui()

    def poll(self) -> None:
        self.status = self.controller.refresh()
        self._update_ui()

    def _update_ui(self) -> None:
        self.indicator.set_status(self.status)
        tooltip = self.status.message
        if self.hotkey_error:
            tooltip += f"\n{self.hotkey_error}"
        self.indicator.setToolTip(tooltip)
        if self.tray is not None:
            self.tray.setIcon(_icon(self.status.state))
            self.tray.setToolTip(tooltip)
        if self.status_item is not None:
            self.status_item.set_status(self.status, tooltip)

    def _should_show_floating_indicator(self) -> bool:
        return self.settings.show_indicator and self.platform_name != "darwin"

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self.settings,
            self.backend.list_devices(),
            show_floating_option=self.platform_name != "darwin",
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.apply_settings(dialog.values())

    def apply_settings(self, settings: AppSettings) -> bool:
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        if settings.start_at_login != self.settings.start_at_login:
            try:
                self.autostart_manager.set_enabled(settings.start_at_login)
            except AutoStartError as error:
                QMessageBox.warning(None, "Start at login", str(error))
                if self.start_hotkeys:
                    self._start_hotkey_listener()
                return False
        self.settings = settings
        self.settings_store.save(self.settings)
        self.controller.set_device_selection(
            selected_device_ids=self.settings.selected_device_ids,
            excluded_device_ids=self.settings.excluded_device_ids,
        )
        self.controller.set_mode(self.settings.mode)
        self.controller.restore_on_exit = self.settings.restore_on_exit
        self.indicator.setVisible(self._should_show_floating_indicator())
        self.status = self.controller.refresh()
        if self.start_hotkeys:
            self._start_hotkey_listener()
        self._update_ui()
        return True

    def shutdown(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        self.controller.restore_initial_state()
        self.settings_store.save(self.settings)
        self.indicator.hide()
        if self.tray is not None:
            self.tray.hide()
        if self.status_item is not None:
            self.status_item.hide()
            self.status_item = None
