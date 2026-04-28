import sys, time, threading, random, json, os
from PyQt6.QtCore import Qt, QPropertyAnimation, QRect, QPoint, QEasingCurve, QTimer
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
                             QComboBox, QSpinBox, QTabWidget, QCheckBox, QLineEdit, QFrame, QGridLayout)
from PyQt6.QtGui import QPalette, QColor, QFont, QMouseEvent
from pynput.mouse import Button, Controller as MouseController, Listener as MouseListener
from pynput.keyboard import GlobalHotKeys, Controller as KeyboardController

# Initialize controllers
mouse = MouseController()
keyboard_controller = KeyboardController()

SETTINGS_FILE = "autoclicker_settings.json"


# ArrayList Window: a separate, customizable, always-on-top, draggable window
class ArrayListWindow(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent_ref = parent  # Reference to main window for enabled settings
        self.setWindowFlags(
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(250, 150)
        self.setStyleSheet("background-color: #333; color: #EEE; border: 1px solid #555;")
        self.layout = QVBoxLayout(self)
        self.label = QLabel("")
        self.layout.addWidget(self.label)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_list)
        self.timer.start(1000)  # update every second
        self.drag_position = QPoint()

    def update_list(self):
        settings = self.parent_ref.get_enabled_settings()
        if settings:
            text = "Enabled Settings:\n" + "\n".join(settings)
        else:
            text = "No settings enabled."
        self.label.setText(text)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()


class AutoClicker(QWidget):
    def __init__(self):
        super().__init__()
        # Remove window frame and set fixed size
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAutoFillBackground(True)
        self.setFixedSize(600, 550)
        self.drag_position = QPoint()

        # Set up modern blue/black palette
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(20, 20, 20))
        self.setPalette(palette)
        self.setStyleSheet("""
            QWidget { color: #EEE; font-family: Arial; }
            QLabel { color: #EEE; }
            QPushButton { background-color: #0066CC; border: none; padding: 6px 12px; border-radius: 4px; }
            QPushButton:hover { background-color: #005BB5; }
            QSpinBox, QComboBox, QLineEdit, QSlider { background-color: #333; border: 1px solid #555; padding: 4px; border-radius: 4px; }
            QTabWidget::pane { border: 1px solid #555; }
            QTabBar::tab { background: #444; padding: 8px; margin: 2px; border-top-left-radius: 4px; border-top-right-radius: 4px; }
            QTabBar::tab:selected { background: #0066CC; }
        """)

        # Global variables for clicking/spamming
        self.hotkeys = None
        self.clicking = False
        self.spamming = False
        self.click_counter = 0
        self.max_clicks = 0  # 0 means unlimited
        self.log_enabled = False
        self.log_file = "click_log.txt"
        self.random_offset = 0  # in pixels; 0 disables randomness
        self.click_duration = 0  # in seconds; 0 means simple click
        self.random_variation = 0  # in ms variation (advanced)

        # For hold-to-click tracking
        self.left_pressed = False
        self.right_pressed = False
        self.middle_pressed = False
        self.current_pressed_button = None  # used when "Use Actual Pressed Button" is enabled

        # For Allow Eating/Bow feature (Utility tab)
        self.allow_eating_bow = False
        self.last_numeric_key = None  # Only numeric keys (as strings) are recorded

        # For WS Tap feature (Utility tab)
        self.ws_tap_enabled = False
        self.ws_tap_triggered = False

        # For ArrayList window (Utility tab)
        self.arraylist_window = None

        # Build UI with organized vertical layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.create_title_bar(main_layout)
        self.create_content_area(main_layout)

        # Smooth fade-in animation
        self.fade_animation = QPropertyAnimation(self, b'geometry')
        self.fade_animation.setDuration(1000)
        self.fade_animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade_animation.setStartValue(QRect(700, 300, 0, 0))
        self.fade_animation.setEndValue(QRect(700, 300, self.width(), self.height()))
        self.fade_animation.start()

        # Start mouse listener (for hold-to-click and WS Tap detection)
        self.mouse_listener = MouseListener(on_click=self.on_mouse_click)
        self.mouse_listener.start()

    def create_title_bar(self, parent_layout):
        title_bar = QFrame()
        title_bar.setStyleSheet("background-color: #222;")
        title_bar.setFixedHeight(40)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(10, 0, 10, 0)
        title_label = QLabel("Polus Script")
        title_label.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        close_btn = QPushButton("X")
        close_btn.setFixedSize(30, 30)
        close_btn.clicked.connect(self.close)
        title_layout.addWidget(close_btn)
        parent_layout.addWidget(title_bar)

    def create_content_area(self, parent_layout):
        content_frame = QFrame()
        content_layout = QHBoxLayout(content_frame)
        content_layout.setContentsMargins(10, 10, 10, 10)
        self.tabs = QTabWidget()
        # Four main tabs: Autoclicker, Chat Spammer, Utility, Settings
        self.autoclick_tab = QWidget()
        self.chat_spammer_tab = QWidget()
        self.utility_tab = QWidget()
        self.settings_tab = QWidget()
        self.tabs.addTab(self.autoclick_tab, "Autoclicker")
        self.tabs.addTab(self.chat_spammer_tab, "Chat Spammer")
        self.tabs.addTab(self.utility_tab, "Utility")
        self.tabs.addTab(self.settings_tab, "Settings")
        content_layout.addWidget(self.tabs)
        parent_layout.addWidget(content_frame)
        self.setup_autoclick_tab()
        self.setup_chat_spammer_tab()
        self.setup_utility_tab()
        self.setup_settings_tab()

    def setup_autoclick_tab(self):
        layout = QVBoxLayout(self.autoclick_tab)
        # Status and click counter at the top
        status_layout = QHBoxLayout()
        self.status_label = QLabel("Status: Idle")
        status_layout.addWidget(self.status_label)
        self.counter_label = QLabel("Clicks: 0")
        status_layout.addWidget(self.counter_label)
        layout.addLayout(status_layout)

        # Organized layout for options (top-to-bottom)
        # Click type
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Click Type:"))
        self.click_type = QComboBox()
        self.click_type.addItems(["Left", "Right", "Middle"])
        type_layout.addWidget(self.click_type)
        self.alternate_checkbox = QCheckBox("Alternate L/R")
        type_layout.addWidget(self.alternate_checkbox)
        layout.addLayout(type_layout)

        # Hold-to-click
        hold_layout = QHBoxLayout()
        self.hold_mode_checkbox = QCheckBox("Enable Hold-to-Click Mode")
        self.hold_mode_checkbox.stateChanged.connect(self.update_hold_options)
        hold_layout.addWidget(self.hold_mode_checkbox)
        self.use_pressed_button_checkbox = QCheckBox("Use Actual Pressed Button")
        self.use_pressed_button_checkbox.setVisible(False)
        hold_layout.addWidget(self.use_pressed_button_checkbox)
        layout.addLayout(hold_layout)

        # Extra options: random offset, click duration
        extra_layout = QHBoxLayout()
        extra_layout.addWidget(QLabel("Random Offset (px):"))
        self.offset_spin = QSpinBox()
        self.offset_spin.setRange(0, 50)
        self.offset_spin.setValue(0)
        extra_layout.addWidget(self.offset_spin)
        extra_layout.addWidget(QLabel("Click Duration (ms):"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(0, 500)
        self.duration_spin.setValue(0)
        extra_layout.addWidget(self.duration_spin)
        layout.addLayout(extra_layout)

        # Control buttons
        btn_layout = QHBoxLayout()
        self.start_button = QPushButton("Start Clicking")
        self.start_button.clicked.connect(self.start_clicking)
        btn_layout.addWidget(self.start_button)
        self.stop_button = QPushButton("Stop Clicking")
        self.stop_button.clicked.connect(self.stop_clicking)
        btn_layout.addWidget(self.stop_button)
        layout.addLayout(btn_layout)

        # Presets and keybind
        preset_layout = QHBoxLayout()
        preset_layout.addWidget(QLabel("Presets:"))
        self.presets_combo = QComboBox()
        self.presets_combo.addItems(["Default", "Fast", "Slow"])
        self.presets_combo.currentIndexChanged.connect(self.apply_preset)
        preset_layout.addWidget(self.presets_combo)
        layout.addLayout(preset_layout)

        keybind_layout = QHBoxLayout()
        keybind_layout.addWidget(QLabel("Toggle Keybind:"))
        self.keybind_edit = QLineEdit()
        self.keybind_edit.setPlaceholderText("e.g. F6")
        keybind_layout.addWidget(self.keybind_edit)
        self.set_keybind_button = QPushButton("Set Keybind")
        self.set_keybind_button.clicked.connect(self.set_keybind)
        keybind_layout.addWidget(self.set_keybind_button)
        layout.addLayout(keybind_layout)

        # Delay and CPS/Interval
        delay_layout = QHBoxLayout()
        delay_layout.addWidget(QLabel("Start Delay (ms):"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 5000)
        self.delay_spin.setValue(0)
        delay_layout.addWidget(self.delay_spin)
        layout.addLayout(delay_layout)

        self.use_cps_checkbox = QCheckBox("Use Target CPS")
        self.use_cps_checkbox.stateChanged.connect(self.toggle_cps)
        layout.addWidget(self.use_cps_checkbox)
        self.interval_layout = QHBoxLayout()
        self.interval_layout.addWidget(QLabel("Interval (ms):"))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 10000)
        self.interval_spin.setValue(100)
        self.interval_layout.addWidget(self.interval_spin)
        layout.addLayout(self.interval_layout)
        self.cps_layout = QHBoxLayout()
        self.cps_layout.addWidget(QLabel("Target CPS:"))
        self.cps_spin = QSpinBox()
        self.cps_spin.setRange(1, 1000)
        self.cps_spin.setValue(10)
        self.cps_layout.addWidget(self.cps_spin)
        self.cps_layout.setEnabled(False)
        layout.addLayout(self.cps_layout)

        # Max clicks option
        max_layout = QHBoxLayout()
        max_layout.addWidget(QLabel("Max Clicks (0 = unlimited):"))
        self.max_click_spin = QSpinBox()
        self.max_click_spin.setRange(0, 1000000)
        self.max_click_spin.setValue(0)
        max_layout.addWidget(self.max_click_spin)
        layout.addLayout(max_layout)

    def setup_chat_spammer_tab(self):
        layout = QVBoxLayout(self.chat_spammer_tab)
        layout.addWidget(QLabel("Chat Spammer Settings"))
        spam_layout = QHBoxLayout()
        spam_layout.addWidget(QLabel("Spam Message:"))
        self.spam_message_edit = QLineEdit()
        self.spam_message_edit.setPlaceholderText("Enter message to spam")
        spam_layout.addWidget(self.spam_message_edit)
        layout.addLayout(spam_layout)
        self.spam_toggle_button = QPushButton("Start Spammer")
        self.spam_toggle_button.clicked.connect(self.toggle_spammer)
        layout.addWidget(self.spam_toggle_button)
        spam_delay_layout = QHBoxLayout()
        spam_delay_layout.addWidget(QLabel("Delay (ms):"))
        self.spam_delay_spin = QSpinBox()
        self.spam_delay_spin.setRange(100, 5000)
        self.spam_delay_spin.setValue(500)
        spam_delay_layout.addWidget(self.spam_delay_spin)
        layout.addLayout(spam_delay_layout)

    def setup_utility_tab(self):
        layout = QVBoxLayout(self.utility_tab)
        layout.addWidget(QLabel("Utility Options"))
        # Allow Eating/Bow option
        self.allow_eating_bow_checkbox = QCheckBox("Allow Eating/Bow")
        self.allow_eating_bow_checkbox.stateChanged.connect(
            lambda state: setattr(self, 'allow_eating_bow', state == Qt.CheckState.Checked)
        )
        layout.addWidget(self.allow_eating_bow_checkbox)
        # WS Tap option
        self.ws_tap_checkbox = QCheckBox("WS Tap")
        self.ws_tap_checkbox.stateChanged.connect(
            lambda state: setattr(self, 'ws_tap_enabled', state == Qt.CheckState.Checked)
        )
        layout.addWidget(self.ws_tap_checkbox)
        # ArrayList option
        self.arraylist_checkbox = QCheckBox("Show Arraylist")
        self.arraylist_checkbox.stateChanged.connect(self.toggle_arraylist)
        layout.addWidget(self.arraylist_checkbox)
        layout.addStretch()

    def setup_settings_tab(self):
        layout = QVBoxLayout(self.settings_tab)
        # Nested tabs for settings
        self.inner_tabs = QTabWidget()
        self.clicker_options_tab = QWidget()
        self.advanced_tab = QWidget()
        self.misc_tab = QWidget()
        self.inner_tabs.addTab(self.clicker_options_tab, "Clicker Options")
        self.inner_tabs.addTab(self.advanced_tab, "Advanced")
        self.inner_tabs.addTab(self.misc_tab, "Misc")
        layout.addWidget(self.inner_tabs)
        # Clicker Options Tab
        clicker_layout = QVBoxLayout(self.clicker_options_tab)
        clicker_layout.addWidget(QLabel("Clicker Options"))
        self.counter_display = QLabel("Total Clicks: 0")
        clicker_layout.addWidget(self.counter_display)
        auto_stop_layout = QHBoxLayout()
        auto_stop_layout.addWidget(QLabel("Auto-stop after clicks:"))
        self.auto_stop_spin = QSpinBox()
        self.auto_stop_spin.setRange(0, 1000000)
        self.auto_stop_spin.setValue(0)
        auto_stop_layout.addWidget(self.auto_stop_spin)
        clicker_layout.addLayout(auto_stop_layout)
        self.reset_counter_btn = QPushButton("Reset Counter")
        self.reset_counter_btn.clicked.connect(self.reset_counter)
        clicker_layout.addWidget(self.reset_counter_btn)
        # Advanced Tab
        adv_layout = QVBoxLayout(self.advanced_tab)
        adv_layout.addWidget(QLabel("Advanced Settings"))
        variation_layout = QHBoxLayout()
        variation_layout.addWidget(QLabel("Random Interval Variation (ms):"))
        self.variation_spin = QSpinBox()
        self.variation_spin.setRange(0, 200)
        self.variation_spin.setValue(0)
        variation_layout.addWidget(self.variation_spin)
        adv_layout.addLayout(variation_layout)
        self.precision_checkbox = QCheckBox("Enable Precision Mode (Disable interval variation)")
        adv_layout.addWidget(self.precision_checkbox)
        self.log_checkbox = QCheckBox("Enable Click Logging")
        adv_layout.addWidget(self.log_checkbox)
        self.log_checkbox.stateChanged.connect(self.toggle_logging)
        # Misc Tab
        misc_layout = QVBoxLayout(self.misc_tab)
        version_label = QLabel("Version: 1.0 - Advanced Autoclicker")
        misc_layout.addWidget(version_label)
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.clicked.connect(self.save_settings)
        misc_layout.addWidget(self.save_btn)
        self.load_btn = QPushButton("Load Settings")
        self.load_btn.clicked.connect(self.load_settings)
        misc_layout.addWidget(self.load_btn)
        self.reset_btn = QPushButton("Reset Settings")
        self.reset_btn.clicked.connect(self.reset_settings)
        misc_layout.addWidget(self.reset_btn)

    def toggle_arraylist(self, state):
        if state == Qt.CheckState.Checked:
            if not self.arraylist_window:
                self.arraylist_window = ArrayListWindow(self)
            self.arraylist_window.show()
        else:
            if self.arraylist_window:
                self.arraylist_window.close()

    def get_enabled_settings(self):
        enabled = []
        if self.alternate_checkbox.isChecked():
            enabled.append("Alternate: On")
        if self.hold_mode_checkbox.isChecked():
            enabled.append("Hold-to-Click: On")
        if self.use_pressed_button_checkbox.isChecked():
            enabled.append("Use Actual Pressed Button: On")
        if self.use_cps_checkbox.isChecked():
            enabled.append("Target CPS: On")
        if self.ws_tap_enabled:
            enabled.append("WS Tap: On")
        if self.allow_eating_bow:
            enabled.append("Allow Eating/Bow: On")
        return enabled

    def update_hold_options(self, state):
        visible = (state == Qt.CheckState.Checked)
        self.use_pressed_button_checkbox.setVisible(visible)

    def on_mouse_click(self, x, y, button, pressed):
        # WS Tap feature: when left button is pressed and WS Tap is enabled,
        # if not already triggered, perform WS tap action.
        if button == Button.left:
            if pressed:
                if self.ws_tap_enabled and not self.ws_tap_triggered:
                    self.ws_tap_triggered = True
                    threading.Thread(target=self.ws_tap_action, daemon=True).start()
            else:
                self.ws_tap_triggered = False

        # Update mouse pressed state and track which button is held
        if button == Button.left:
            self.left_pressed = pressed
        elif button == Button.right:
            self.right_pressed = pressed
        elif button == Button.middle:
            self.middle_pressed = pressed
        self.mouse_pressed = self.left_pressed or self.right_pressed or self.middle_pressed
        if pressed:
            self.current_pressed_button = button
        else:
            if self.current_pressed_button == button:
                self.current_pressed_button = None

    def ws_tap_action(self):
        # WS Tap: press 's', then 'w', then click left mouse twice.
        keyboard_controller.press('s')
        keyboard_controller.release('s')
        time.sleep(0.05)
        keyboard_controller.press('w')
        keyboard_controller.release('w')
        time.sleep(0.05)
        mouse.click(Button.left)
        time.sleep(0.05)
        mouse.click(Button.left)

    def keyPressEvent(self, event):
        # If focus is not on an input widget, capture only numeric keys
        if self.focusWidget() is None or not isinstance(self.focusWidget(), QLineEdit):
            key_text = event.text()
            if key_text and key_text.isdigit():
                self.last_numeric_key = key_text
            event.accept()
        else:
            super().keyPressEvent(event)

    def set_keybind(self):
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None
        key = self.keybind_edit.text().strip()
        if key:
            formatted_key = key.lower() if len(key) == 1 else f"<{key.lower()}>"
            self.hotkeys = GlobalHotKeys({formatted_key: self.toggle_clicking})
            self.hotkeys.start()
            self.status_label.setText(f"Hotkey set to {key}")

    def toggle_clicking(self):
        if self.clicking:
            self.stop_clicking()
        else:
            self.start_clicking()

    def apply_preset(self, index):
        if index == 0:  # Default
            self.delay_spin.setValue(0)
            self.interval_spin.setValue(100)
            self.cps_spin.setValue(10)
            self.offset_spin.setValue(0)
            self.duration_spin.setValue(0)
        elif index == 1:  # Fast
            self.delay_spin.setValue(0)
            self.interval_spin.setValue(50)
            self.cps_spin.setValue(20)
            self.offset_spin.setValue(2)
            self.duration_spin.setValue(10)
        elif index == 2:  # Slow
            self.delay_spin.setValue(500)
            self.interval_spin.setValue(200)
            self.cps_spin.setValue(5)
            self.offset_spin.setValue(0)
            self.duration_spin.setValue(0)

    def toggle_cps(self, state):
        enabled = (state == Qt.CheckState.Checked)
        self.cps_layout.setEnabled(enabled)
        self.interval_layout.setEnabled(not enabled)

    def start_clicking(self):
        if self.delay_spin.value() > 0:
            time.sleep(self.delay_spin.value() / 1000)
        self.random_offset = self.offset_spin.value()
        self.click_duration = self.duration_spin.value() / 1000  # Convert ms to seconds
        self.random_variation = self.variation_spin.value()
        self.max_clicks = self.max_click_spin.value() or 0
        self.click_counter = 0
        self.update_counter_display()
        self.clicking = True
        self.status_label.setText("Status: Clicking")
        threading.Thread(target=self.autoclick, daemon=True).start()

    def stop_clicking(self):
        self.clicking = False
        self.status_label.setText("Status: Stopped")

    def autoclick(self):
        alternate = self.alternate_checkbox.isChecked()
        left_turn = True
        while self.clicking:
            # If hold-to-click is enabled, only click when a button is held.
            if self.hold_mode_checkbox.isChecked():
                if self.use_pressed_button_checkbox.isChecked():
                    btn = self.current_pressed_button
                    if btn is None:
                        time.sleep(0.005)
                        continue
                else:
                    if self.left_pressed:
                        btn = Button.left
                    elif self.right_pressed:
                        btn = Button.right
                    elif self.middle_pressed:
                        btn = Button.middle
                    else:
                        time.sleep(0.005)
                        continue
            elif alternate:
                btn = Button.left if left_turn else Button.right
                left_turn = not left_turn
            else:
                btn = {"Left": Button.left, "Right": Button.right, "Middle": Button.middle}[
                    self.click_type.currentText()]
            # If Allow Eating/Bow is enabled, only click if the last numeric key was 1 or 3.
            if self.allow_eating_bow:
                if self.last_numeric_key not in ['1', '3']:
                    time.sleep(0.005)
                    continue
                else:
                    self.last_numeric_key = None
            # Apply random offset if enabled
            if self.random_offset > 0:
                offset_x = random.randint(-self.random_offset, self.random_offset)
                offset_y = random.randint(-self.random_offset, self.random_offset)
                pos = mouse.position
                mouse.position = (pos[0] + offset_x, pos[1] + offset_y)
            mouse.press(btn)
            if self.click_duration > 0:
                time.sleep(self.click_duration)
            mouse.release(btn)
            self.click_counter += 1
            self.update_counter_display()
            if self.max_clicks and self.click_counter >= self.max_clicks:
                self.stop_clicking()
                break
            if self.use_cps_checkbox.isChecked():
                base_delay = 1 / self.cps_spin.value()
            else:
                base_delay = self.interval_spin.value() / 1000
            if not self.precision_checkbox.isChecked() and self.random_variation > 0:
                delay = base_delay + random.uniform(-self.random_variation, self.random_variation) / 1000
                delay = max(0.001, delay)
            else:
                delay = base_delay
            time.sleep(delay)

    def update_counter_display(self):
        self.counter_label.setText(f"Clicks: {self.click_counter}")
        self.counter_display.setText(f"Total Clicks: {self.click_counter}")

    def reset_counter(self):
        self.click_counter = 0
        self.update_counter_display()

    def toggle_spammer(self):
        if self.spamming:
            self.spamming = False
            self.spam_toggle_button.setText("Start Spammer")
        else:
            self.spamming = True
            self.spam_toggle_button.setText("Stop Spammer")
            threading.Thread(target=self.chat_spammer, daemon=True).start()

    def chat_spammer(self):
        message = self.spam_message_edit.text()
        delay = self.spam_delay_spin.value() / 1000
        if not message:
            return
        while self.spamming:
            keyboard_controller.press('/')
            keyboard_controller.release('/')
            time.sleep(0.05)
            keyboard_controller.type(message)
            time.sleep(0.05)
            keyboard_controller.press('enter')
            keyboard_controller.release('enter')
            time.sleep(delay)

    def toggle_logging(self, state):
        self.log_enabled = (state == Qt.CheckState.Checked)
        if self.log_enabled:
            with open(self.log_file, "w") as f:
                f.write("Click Log Started\n")

    def log_click(self):
        if self.log_enabled:
            with open(self.log_file, "a") as f:
                f.write(f"Click at {time.time()}\n")

    def save_settings(self):
        settings = {
            "click_type": self.click_type.currentText(),
            "alternate": self.alternate_checkbox.isChecked(),
            "hold_mode": self.hold_mode_checkbox.isChecked(),
            "use_pressed": self.use_pressed_button_checkbox.isChecked(),
            "random_offset": self.offset_spin.value(),
            "click_duration": self.duration_spin.value(),
            "delay": self.delay_spin.value(),
            "use_cps": self.use_cps_checkbox.isChecked(),
            "interval": self.interval_spin.value(),
            "cps": self.cps_spin.value(),
            "max_clicks": self.max_click_spin.value(),
            "spam_message": self.spam_message_edit.text(),
            "spam_delay": self.spam_delay_spin.value(),
            "variation": self.variation_spin.value(),
            "precision": self.precision_checkbox.isChecked(),
            "log_enabled": self.log_enabled
        }
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=4)
        self.status_label.setText("Settings Saved.")

    def load_settings(self):
        if not os.path.exists(SETTINGS_FILE):
            self.status_label.setText("No settings file found.")
            return
        with open(SETTINGS_FILE, "r") as f:
            settings = json.load(f)
        idx = self.click_type.findText(settings.get("click_type", "Left"))
        if idx != -1:
            self.click_type.setCurrentIndex(idx)
        self.alternate_checkbox.setChecked(settings.get("alternate", False))
        self.hold_mode_checkbox.setChecked(settings.get("hold_mode", False))
        self.use_pressed_button_checkbox.setChecked(settings.get("use_pressed", False))
        self.offset_spin.setValue(settings.get("random_offset", 0))
        self.duration_spin.setValue(settings.get("click_duration", 0))
        self.delay_spin.setValue(settings.get("delay", 0))
        self.use_cps_checkbox.setChecked(settings.get("use_cps", False))
        self.interval_spin.setValue(settings.get("interval", 100))
        self.cps_spin.setValue(settings.get("cps", 10))
        self.max_click_spin.setValue(settings.get("max_clicks", 0))
        self.spam_message_edit.setText(settings.get("spam_message", ""))
        self.spam_delay_spin.setValue(settings.get("spam_delay", 500))
        self.variation_spin.setValue(settings.get("variation", 0))
        self.precision_checkbox.setChecked(settings.get("precision", False))
        self.log_checkbox.setChecked(settings.get("log_enabled", False))
        self.status_label.setText("Settings Loaded.")

    def reset_settings(self):
        self.click_type.setCurrentIndex(0)
        self.alternate_checkbox.setChecked(False)
        self.hold_mode_checkbox.setChecked(False)
        self.use_pressed_button_checkbox.setChecked(False)
        self.offset_spin.setValue(0)
        self.duration_spin.setValue(0)
        self.delay_spin.setValue(0)
        self.use_cps_checkbox.setChecked(False)
        self.interval_spin.setValue(100)
        self.cps_spin.setValue(10)
        self.max_click_spin.setValue(0)
        self.spam_message_edit.clear()
        self.spam_delay_spin.setValue(500)
        self.variation_spin.setValue(0)
        self.precision_checkbox.setChecked(False)
        self.log_checkbox.setChecked(False)
        self.status_label.setText("Settings Reset.")

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def closeEvent(self, event):
        self.fade_animation.setStartValue(QRect(self.x(), self.y(), self.width(), self.height()))
        self.fade_animation.setEndValue(QRect(self.x(), self.y(), 0, 0))
        self.fade_animation.start()
        time.sleep(0.7)
        if self.hotkeys:
            self.hotkeys.stop()
        event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = AutoClicker()
    window.show()
    sys.exit(app.exec())
