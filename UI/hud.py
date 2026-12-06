
import math
import sys
from PySide6.QtCore import Qt, QTimer, QPoint, QRectF, QObject, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QCheckBox,
    QProgressBar,
    QFrame,
)

try:
    from UI.themes import THEMES, VOICE_PRESETS, build_stylesheet
    from UI.settings_manager import SettingsManager
except ImportError:
    from themes import THEMES, VOICE_PRESETS, build_stylesheet
    from settings_manager import SettingsManager


STATE_COLORS = {
    "SLEEPING": "#64748B",   # Dim slate
    "LISTENING": "#00F0FF",  # Electric cyan
    "THINKING": "#FFB800",   # Amber gold
    "SPEAKING": "#10B981",   # Emerald green
}


class HudBridge(QObject):
    """Thread-safe signal bridge between voice_jarvis.py and the Qt main thread."""
    state_changed = Signal(str)
    shutdown_requested = Signal(str)


class ArcReactorWidget(QWidget):
    """Animated concentric Jarvis Arc Reactor core driven by assistant state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 44)
        self.state = "SLEEPING"
        self.angle = 0.0
        self.pulse = 0.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)

    def set_state(self, state: str):
        self.state = state
        self.update()

    def _tick(self):
        speeds = {
            "SLEEPING": (0.8, 0.05),
            "LISTENING": (3.5, 0.14),
            "THINKING": (7.0, 0.10),
            "SPEAKING": (4.5, 0.22),
        }
        rot_speed, pulse_speed = speeds.get(self.state, (1.0, 0.05))
        self.angle = (self.angle + rot_speed) % 360
        self.pulse = (self.pulse + pulse_speed) % (2 * math.pi)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        color = QColor(STATE_COLORS.get(self.state, "#00F0FF"))
        cx, cy = self.width() / 2, self.height() / 2

        outer_pen = QPen(color, 2.2)
        painter.setPen(outer_pen)
        outer_rect = QRectF(4, 4, self.width() - 8, self.height() - 8)
        for i in range(3):
            start_deg = int((self.angle + i * 120) * 16)
            painter.drawArc(outer_rect, start_deg, int(75 * 16))

        inner_color = QColor(color)
        inner_color.setAlpha(170)
        painter.setPen(QPen(inner_color, 1.5))
        inner_rect = QRectF(10, 10, self.width() - 20, self.height() - 20)
        for i in range(2):
            start_deg = int((-self.angle * 1.4 + i * 180) * 16)
            painter.drawArc(inner_rect, start_deg, int(110 * 16))

        pulse_factor = 0.75 + 0.25 * math.sin(self.pulse)
        core_radius = (7.5 if self.state != "SLEEPING" else 5.5) * pulse_factor

        gradient = QRadialGradient(cx, cy, core_radius * 1.6)
        glow_center = QColor(color)
        glow_center.setAlpha(240 if self.state != "SLEEPING" else 130)
        glow_edge = QColor(color)
        glow_edge.setAlpha(0)
        gradient.setColorAt(0.0, glow_center)
        gradient.setColorAt(1.0, glow_edge)

        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(
            QRectF(
                cx - core_radius * 1.5,
                cy - core_radius * 1.5,
                core_radius * 3,
                core_radius * 3,
            )
        )


class JarvisHUD(QWidget):
    def __init__(self, settings: SettingsManager, bridge: HudBridge):
        super().__init__()
        self.settings = settings
        self.bridge = bridge
        self.current_state = "SLEEPING"
        self.expanded = False

        self._drag_pos: QPoint | None = None
        self._press_pos: QPoint | None = None

        self._setup_window()
        self._build_ui()
        self._load_saved_controls()
        self._setup_watchdogs()
        self._position_bottom_center()

        # Connect thread-safe signals from voice_jarvis
        self.bridge.state_changed.connect(self.set_state)
        self.bridge.shutdown_requested.connect(self._trigger_shutdown)

    def _setup_window(self):
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(340)

    def _build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self.container = QFrame()
        self.container.setObjectName("HudContainer")
        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # --- MODE A: Minimal Floating Pill ---
        pill_widget = QWidget()
        pill_layout = QHBoxLayout(pill_widget)
        pill_layout.setContentsMargins(14, 10, 16, 10)
        pill_layout.setSpacing(12)

        self.reactor = ArcReactorWidget()
        pill_layout.addWidget(self.reactor)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.state_label = QLabel("SLEEPING")
        self.state_label.setObjectName("StateLabel")
        self.sub_label = QLabel("STANDBY // SAY 'HEY JARVIS'")
        self.sub_label.setObjectName("SubLabel")
        text_col.addWidget(self.state_label)
        text_col.addWidget(self.sub_label)
        pill_layout.addLayout(text_col, stretch=1)

        self.chevron_label = QLabel("▾")
        self.chevron_label.setObjectName("StateLabel")
        pill_layout.addWidget(self.chevron_label)

        container_layout.addWidget(pill_widget)

        # --- MODE B: Click-to-Expand Control Panel ---
        self.control_panel = QFrame()
        self.control_panel.setObjectName("ControlPanel")
        self.control_panel.setVisible(False)
        panel_layout = QVBoxLayout(self.control_panel)
        panel_layout.setContentsMargins(16, 14, 16, 14)
        panel_layout.setSpacing(10)

        # 1. Theme Choice
        theme_lbl = QLabel("HUD Theme")
        theme_lbl.setProperty("class", "SectionTitle")
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES.keys()))
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        panel_layout.addWidget(theme_lbl)
        panel_layout.addWidget(self.theme_combo)

        # 2. Three Voice Options
        voice_lbl = QLabel("Voice Profile (edge-tts)")
        voice_lbl.setProperty("class", "SectionTitle")
        self.voice_combo = QComboBox()
        self.voice_combo.addItems(list(VOICE_PRESETS.keys()))
        self.voice_combo.currentTextChanged.connect(self._on_voice_changed)
        panel_layout.addWidget(voice_lbl)
        panel_layout.addWidget(self.voice_combo)

        # 3. Daily Runtime Limit
        runtime_row = QHBoxLayout()
        runtime_lbl = QLabel("Daily Limit (mins, 0 = Off)")
        runtime_lbl.setProperty("class", "SectionTitle")
        self.runtime_spin = QSpinBox()
        self.runtime_spin.setRange(0, 480)
        self.runtime_spin.setSingleStep(15)
        self.runtime_spin.valueChanged.connect(self._on_limit_changed)
        runtime_row.addWidget(runtime_lbl, stretch=1)
        runtime_row.addWidget(self.runtime_spin)
        panel_layout.addLayout(runtime_row)

        self.runtime_status_lbl = QLabel("")
        self.runtime_status_lbl.setObjectName("SubLabel")
        panel_layout.addWidget(self.runtime_status_lbl)

        self.runtime_bar = QProgressBar()
        self.runtime_bar.setRange(0, 100)
        self.runtime_bar.setTextVisible(False)
        panel_layout.addWidget(self.runtime_bar)

        # 4. Automatic Game Mode Toggle
        self.game_mode_cb = QCheckBox("Auto Game Mode (Shutdown on Game Launch)")
        self.game_mode_cb.toggled.connect(self._on_game_mode_toggled)
        panel_layout.addWidget(self.game_mode_cb)

        # Quit Button
        quit_btn = QPushButton("SHUTDOWN JARVIS")
        quit_btn.setObjectName("QuitBtn")
        quit_btn.clicked.connect(lambda: self._trigger_shutdown("Manual user shutdown"))
        panel_layout.addWidget(quit_btn)

        container_layout.addWidget(self.control_panel)
        root_layout.addWidget(self.container)

    def _load_saved_controls(self):
        saved_theme = self.settings.data.get("theme", "Arc Cyan")
        self.theme_combo.setCurrentText(saved_theme)
        self.setStyleSheet(build_stylesheet(saved_theme))

        saved_voice = self.settings.data.get("voice_label", "Ryan (UK — Classic Jarvis)")
        self.voice_combo.setCurrentText(saved_voice)

        self.runtime_spin.setValue(self.settings.data.get("daily_limit_minutes", 120))
        self.game_mode_cb.setChecked(self.settings.data.get("game_mode_enabled", True))
        self._refresh_runtime_ui()

    def _setup_watchdogs(self):
        # 1-second timer for daily runtime limit
        self.runtime_timer = QTimer(self)
        self.runtime_timer.timeout.connect(self._on_runtime_tick)
        self.runtime_timer.start(1000)

        # 4-second timer for Game Mode process detection
        self.game_timer = QTimer(self)
        self.game_timer.timeout.connect(self._on_game_check)
        self.game_timer.start(4000)

    def _on_theme_changed(self, theme_name: str):
        self.settings.data["theme"] = theme_name
        self.settings.save()
        self.setStyleSheet(build_stylesheet(theme_name))

    def _on_voice_changed(self, voice_label: str):
        self.settings.data["voice_label"] = voice_label
        self.settings.save()

    def _on_limit_changed(self, minutes: int):
        self.settings.data["daily_limit_minutes"] = minutes
        self.settings.save()
        self._refresh_runtime_ui()

    def _on_game_mode_toggled(self, checked: bool):
        self.settings.data["game_mode_enabled"] = checked
        self.settings.save()

    def _refresh_runtime_ui(self):
        self.runtime_bar.setValue(self.settings.usage_percent())
        self.runtime_status_lbl.setText(f"RUNTIME QUOTA: {self.settings.remaining_text()}")

    def _on_runtime_tick(self):
        expired = self.settings.tick_second()
        self._refresh_runtime_ui()
        if expired:
            self._trigger_shutdown("Daily runtime limit reached")

    def _on_game_check(self):
        game_exe = self.settings.detect_running_game()
        if game_exe:
            self._trigger_shutdown(f"Game Mode triggered ({game_exe} detected)")

    def _trigger_shutdown(self, reason: str):
        print(f"[Jarvis HUD] Shutting down: {reason}")
        self.settings.save()
        QApplication.quit()

    def _position_bottom_center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        x = (screen.width() - self.width()) // 2
        y = screen.height() - self.height() - 28
        self.move(x, y)

    def set_state(self, state: str):
        self.current_state = state
        self.reactor.set_state(state)
        self.state_label.setText(state)
        subtitles = {
            "SLEEPING": "STANDBY // SAY 'HEY JARVIS'",
            "LISTENING": "CAPTURING VOICE // 16KHZ",
            "THINKING": "PROCESSING // QWEN3:4B LOCAL",
            "SPEAKING": "AUDIO OUTPUT // EDGE-TTS",
        }
        self.sub_label.setText(subtitles.get(state, "JARVIS LITE"))

    def toggle_panel(self):
        self.expanded = not self.expanded
        self.control_panel.setVisible(self.expanded)
        self.chevron_label.setText("▴" if self.expanded else "▾")

        old_bottom = self.y() + self.height()
        self.adjustSize()
        new_y = max(20, old_bottom - self.height())
        self.move(self.x(), new_y)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_pos = self._press_pos - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            moved_distance = (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
            if moved_distance < 6 and event.position().y() <= 66:
                self.toggle_panel()
            self._press_pos = None
            self._drag_pos = None
            event.accept()