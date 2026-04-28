import sys
import time
import threading
import random
from PyQt6.QtCore import Qt, QPoint, QTimer, pyqtSignal, QObject
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
                             QFrame, QSlider, QLineEdit, QGraphicsDropShadowEffect)
from PyQt6.QtGui import QColor, QFont, QMouseEvent
from pynput.mouse import Button, Controller as MouseController, Listener as MouseListener
from pynput.keyboard import Controller as KeyboardController, Listener as KeyboardListener, Key


# --- GLOBAL CONFIGURATION & STATE ---

class GlobalState:
    def __init__(self):
        # Combat
        self.clicking = False
        self.left_click = True
        self.cps = 12
        self.random_var = 2
        self.extra_random_offset = 0
        self.clicks_done = 0
        self.only_on_hold = False
        self.mouse_held = False
        self.weapon_only = False
        self.current_slot = 1

        # Movement / Scaffold
        self.scaffold = False
        self.scaffold_turn = 600  # Pixels to turn horizontally (User must tune this for 180 deg)
        self.scaffold_pitch = 100  # Pixels to look down
        self.scaffold_delay = 150  # ms between placements

        # Utility
        self.spamming = False
        self.spam_msg = "Get good!"
        self.spam_delay = 2000
        self.ws_tap_enabled = False

        # Visuals / Customization
        self.gui_visible = True
        self.binding_mode = None

        # Theme
        self.rainbow_mode = True
        self.theme_color = [0, 168, 255]  # Default Blue (R, G, B)

    def get_color_str(self):
        return f"rgb({self.theme_color[0]}, {self.theme_color[1]}, {self.theme_color[2]})"

    def get_qcolor(self):
        return QColor(self.theme_color[0], self.theme_color[1], self.theme_color[2])


STATE = GlobalState()
mouse = MouseController()
keyboard = KeyboardController()


# --- WORKER THREADS ---

class LogicThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True

    def run(self):
        while self.running:
            if STATE.gui_visible:
                time.sleep(0.1)
                continue

            # --- SCAFFOLD LOGIC ---
            if STATE.scaffold:
                # Logic: Snap turn, Look down, Right click, Snap back

                # 1. Turn
                mouse.move(STATE.scaffold_turn, STATE.scaffold_pitch)
                time.sleep(0.01)

                # 2. Place Block
                mouse.press(Button.right)
                time.sleep(0.02)
                mouse.release(Button.right)

                # 3. Revert View
                time.sleep(0.01)
                mouse.move(-STATE.scaffold_turn, -STATE.scaffold_pitch)

                # 4. Wait
                time.sleep(STATE.scaffold_delay / 1000.0)

            # --- AUTOCLICKER LOGIC ---
            elif STATE.clicking:
                should_click = True
                if STATE.only_on_hold and not STATE.mouse_held: should_click = False
                if STATE.weapon_only and STATE.current_slot not in [1, 3]: should_click = False

                if should_click:
                    btn = Button.left if STATE.left_click else Button.right
                    orig_pos = mouse.position

                    # Jitter
                    if STATE.extra_random_offset > 0:
                        off = STATE.extra_random_offset
                        mouse.position = (orig_pos[0] + random.randint(-off, off),
                                          orig_pos[1] + random.randint(-off, off))

                    mouse.press(btn)
                    time.sleep(random.uniform(0.02, 0.05))
                    mouse.release(btn)

                    if STATE.extra_random_offset > 0:
                        mouse.position = orig_pos

                    STATE.clicks_done += 1

                    # CPS Calculation
                    target_delay = 1.0 / STATE.cps
                    variance = (random.uniform(-STATE.random_var, STATE.random_var) / 100.0) * target_delay
                    time.sleep(max(0.01, target_delay + variance))
                else:
                    time.sleep(0.01)
            else:
                time.sleep(0.01)


class SpammerThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True

    def run(self):
        while self.running:
            if STATE.spamming and not STATE.gui_visible:
                keyboard.press('/')
                keyboard.release('/')
                time.sleep(0.05)
                keyboard.type(STATE.spam_msg)
                time.sleep(0.05)
                keyboard.press(Key.enter)
                keyboard.release(Key.enter)
                time.sleep(STATE.spam_delay / 1000)
            else:
                time.sleep(0.1)


# --- INPUT MANAGER ---

class InputManager(QObject):
    toggle_gui_signal = pyqtSignal()
    update_bind_label_signal = pyqtSignal(object, str)
    update_style_signal = pyqtSignal()  # Signal to refresh UI colors

    def __init__(self):
        super().__init__()
        self.binds = {}
        self.k_listener = KeyboardListener(on_release=self.on_key_release)
        self.k_listener.start()
        self.m_listener = MouseListener(on_click=self.on_click)
        self.m_listener.start()

    def on_key_release(self, key):
        if hasattr(key, 'char') and key.char in [str(i) for i in range(1, 10)]:
            try:
                STATE.current_slot = int(key.char)
            except:
                pass

        if STATE.binding_mode:
            target_callback, ui_button = STATE.binding_mode
            if key == Key.esc:
                keys_to_remove = [k for k, v in self.binds.items() if v == target_callback]
                for k in keys_to_remove: del self.binds[k]
                self.update_bind_label_signal.emit(ui_button, "None")
            else:
                keys_to_remove = [k for k, v in self.binds.items() if v == target_callback]
                for k in keys_to_remove: del self.binds[k]
                self.binds[key] = target_callback
                name = key.char.upper() if hasattr(key, 'char') else str(key).replace("Key.", "").upper()
                self.update_bind_label_signal.emit(ui_button, name)
            STATE.binding_mode = None
            return

        if key == Key.shift_r:
            self.toggle_gui_signal.emit()
            return

        if key in self.binds:
            self.binds[key]()

    def on_click(self, x, y, button, pressed):
        if button == Button.left: STATE.mouse_held = pressed
        if button == Button.left and pressed and STATE.ws_tap_enabled and not STATE.gui_visible:
            threading.Thread(target=self.do_ws_tap, daemon=True).start()

    def do_ws_tap(self):
        time.sleep(0.03)
        keyboard.press('s');
        time.sleep(0.02);
        keyboard.release('s')
        keyboard.press('w');
        time.sleep(0.08);
        keyboard.release('w')


INPUT_SIGNALS = InputManager()


# --- UI COMPONENTS ---

class ModernSlider(QWidget):
    def __init__(self, label_text, min_val, max_val, init_val, callback):
        super().__init__()
        self.callback = callback
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(5, 2, 5, 5)
        self.layout.setSpacing(2)

        self.label_row = QHBoxLayout()
        self.label = QLabel(label_text)
        self.label.setFont(QFont("Verdana", 8))
        self.label.setStyleSheet("color: #cfcfcf;")
        self.val_label = QLabel(str(init_val))
        self.val_label.setFont(QFont("Verdana", 8))
        self.val_label.setStyleSheet("color: #aaaaaa;")
        self.label_row.addWidget(self.label)
        self.label_row.addStretch()
        self.label_row.addWidget(self.val_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(min_val, max_val)
        self.slider.setValue(init_val)
        self.update_slider_style()
        self.slider.valueChanged.connect(self.on_change)

        INPUT_SIGNALS.update_style_signal.connect(self.update_slider_style)

        self.layout.addLayout(self.label_row)
        self.layout.addWidget(self.slider)

    def update_slider_style(self):
        color = STATE.get_color_str()
        self.slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{ height: 4px; background: #333; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: {color}; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px; }}
        """)

    def on_change(self, val):
        self.val_label.setText(str(val))
        self.callback(val)


class BindButton(QPushButton):
    def __init__(self, toggle_func):
        super().__init__("[Bind]")
        self.toggle_func = toggle_func
        self.setFixedSize(50, 20)
        self.update_style()
        self.clicked.connect(self.start_binding)
        INPUT_SIGNALS.update_bind_label_signal.connect(self.update_text)
        INPUT_SIGNALS.update_style_signal.connect(self.update_style)

    def start_binding(self):
        self.setText("...")
        color = STATE.get_color_str()
        self.setStyleSheet(
            f"QPushButton {{ background-color: #222; color: {color}; border: 1px solid {color}; border-radius: 3px; font-family: Verdana; font-size: 9px; }}")
        STATE.binding_mode = (self.toggle_func, self)

    def update_style(self):
        # Normal State
        self.setStyleSheet("""
            QPushButton { background-color: #222; color: #777; border: 1px solid #333; border-radius: 3px; font-family: Verdana; font-size: 9px; }
            QPushButton:hover { border: 1px solid #555; }
        """)

    def update_text(self, widget, text):
        if widget == self:
            self.setText(f"[{text}]")
            self.update_style()


class ModuleRow(QWidget):
    def __init__(self, text, state_obj, attr_name, callback=None):
        super().__init__()
        self.text = text
        self.state_obj = state_obj
        self.attr_name = attr_name
        self.callback = callback

        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(5, 2, 5, 2)

        self.btn = QPushButton(text)
        self.btn.setCheckable(True)
        self.btn.clicked.connect(self.on_toggle)
        self.btn.setFont(QFont("Verdana", 9))

        self.bind_btn = BindButton(self.toggle_external)

        INPUT_SIGNALS.update_style_signal.connect(self.update_style)

        self.layout.addWidget(self.btn)
        self.layout.addStretch()
        self.layout.addWidget(self.bind_btn)
        self.update_style()

    def on_toggle(self):
        val = self.btn.isChecked()
        setattr(self.state_obj, self.attr_name, val)
        self.update_style()
        if self.callback: self.callback(val)

    def toggle_external(self):
        new_val = not getattr(self.state_obj, self.attr_name)
        setattr(self.state_obj, self.attr_name, new_val)
        self.btn.setChecked(new_val)
        self.update_style()
        if self.callback: self.callback(new_val)

    def update_style(self):
        color = STATE.get_color_str()
        if self.btn.isChecked():
            self.btn.setStyleSheet(
                f"text-align: left; color: {color}; border: none; background: none; font-weight: bold;")
        else:
            self.btn.setStyleSheet("text-align: left; color: #aaaaaa; border: none; background: none;")


class CheatPanel(QWidget):
    def __init__(self, title, x, y, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.move(x, y)
        self.setFixedWidth(190)

        INPUT_SIGNALS.update_style_signal.connect(self.update_header_style)

        self.dragging = False
        self.drag_pos = QPoint()

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self.header = QFrame()
        self.header.setFixedHeight(35)
        self.update_header_style()

        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 10, 0)

        self.title_label = QLabel(title)
        self.title_label.setFont(QFont("Verdana", 11, QFont.Weight.Bold))
        self.title_label.setStyleSheet("color: white; background: transparent;")

        self.toggle_btn = QPushButton("-")
        self.toggle_btn.setFixedSize(20, 20)
        self.toggle_btn.setStyleSheet("color: #aaa; border: none; font-weight: bold; background: transparent;")
        self.toggle_btn.clicked.connect(self.toggle_content)

        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.toggle_btn)

        self.content_frame = QFrame()
        self.content_frame.setStyleSheet(
            "background-color: rgba(26, 26, 26, 235); border-bottom-left-radius: 6px; border-bottom-right-radius: 6px;")
        self.content_layout = QVBoxLayout(self.content_frame)
        self.content_layout.setContentsMargins(5, 10, 5, 10)
        self.content_layout.setSpacing(8)

        self.main_layout.addWidget(self.header)
        self.main_layout.addWidget(self.content_frame)
        self.expanded = True

    def update_header_style(self):
        color = STATE.get_color_str()
        self.header.setStyleSheet(f"""
            QFrame {{
                background-color: rgba(20, 20, 20, 245); 
                border-top-left-radius: 6px; 
                border-top-right-radius: 6px;
                border-bottom: 2px solid {color};
            }}
        """)

    def add_widget(self, widget):
        self.content_layout.addWidget(widget)

    def toggle_content(self):
        if self.expanded:
            self.content_frame.hide()
            self.toggle_btn.setText("+")
            self.expanded = False
            self.setFixedHeight(35)
        else:
            self.content_frame.show()
            self.toggle_btn.setText("-")
            self.expanded = True
            self.adjustSize()

    def mousePressEvent(self, event: QMouseEvent):
        self.raise_()
        if event.button() == Qt.MouseButton.LeftButton and self.header.geometry().contains(event.pos()):
            self.dragging = True
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self.dragging and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self.dragging = False


# --- ARRAY LIST ---
class nigger(QWidget):
    print('disabled arraylist for now')

class ArrayList(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        screen_geo = QApplication.primaryScreen().geometry()
        # Adjusted position and width
        self.setFixedSize(300, 600)
        self.move(screen_geo.width() - 310, 100)

        self.layout = QVBoxLayout(self)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        self.layout.setSpacing(2)
        self.layout.setContentsMargins(0, 0, 10, 0)  # Margin on right

        self.labels = {}
        self.hue = 0.0
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_display)
        self.timer.start(50)
        self.show()

    def update_display(self):
        active_modules = []
        if STATE.clicking: active_modules.append("Autoclicker")
        if STATE.scaffold: active_modules.append("Scaffold")
        if STATE.spamming: active_modules.append("Spammer")
        if STATE.ws_tap_enabled: active_modules.append("WS-Tap")
        if STATE.weapon_only: active_modules.append("WeaponOnly")

        # Sort: Longest text first
        active_modules.sort(key=len, reverse=True)

        current_keys = list(self.labels.keys())
        for k in current_keys:
            if k not in active_modules:
                self.layout.removeWidget(self.labels[k])
                self.labels[k].deleteLater()
                del self.labels[k]

        current_hue = self.hue
        for mod in active_modules:
            # Color Logic
            if STATE.rainbow_mode:
                color = QColor.fromHslF(current_hue, 0.9, 0.6)
                current_hue += 0.05
                if current_hue > 1.0: current_hue -= 1.0
            else:
                color = STATE.get_qcolor()

            color_str = color.name()

            if mod not in self.labels:
                lbl = QLabel(mod)
                lbl.setFont(QFont("Verdana", 13, QFont.Weight.Bold))
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight)  # Text aligns right

                effect = QGraphicsDropShadowEffect()
                effect.setBlurRadius(15)
                effect.setColor(color)
                effect.setOffset(0, 0)
                lbl.setGraphicsEffect(effect)

                self.layout.addWidget(lbl)
                self.labels[mod] = lbl

            lbl_obj = self.labels[mod]
            lbl_obj.setStyleSheet(f"color: {color_str}; background: transparent;")
            lbl_obj.graphicsEffect().setColor(color)

        self.hue += 0.01
        if self.hue > 1.0: self.hue = 0.0


# --- MAIN APP ---

class PolusClient:
    def __init__(self):
        self.panels = []

        # 1. COMBAT PANEL
        self.combat = CheatPanel("Combat", 50, 80)
        self.combat.add_widget(ModuleRow("Autoclicker", STATE, 'clicking'))
        self.combat.add_widget(ModernSlider("CPS", 1, 20, 12, lambda v: setattr(STATE, 'cps', v)))
        self.combat.add_widget(ModernSlider("Randomness", 0, 10, 2, lambda v: setattr(STATE, 'random_var', v)))
        self.combat.add_widget(ModuleRow("Only on Hold", STATE, 'only_on_hold'))
        self.combat.add_widget(ModuleRow("Weapon Only", STATE, 'weapon_only'))
        self.panels.append(self.combat)

        # 2. MOVEMENT PANEL (Scaffold)
        self.move_panel = CheatPanel("Movement", 260, 80)
        self.move_panel.add_widget(ModuleRow("Scaffold", STATE, 'scaffold'))
        self.move_panel.add_widget(
            ModernSlider("Turn (px)", 100, 2000, 600, lambda v: setattr(STATE, 'scaffold_turn', v)))
        self.move_panel.add_widget(
            ModernSlider("Pitch (px)", 0, 500, 100, lambda v: setattr(STATE, 'scaffold_pitch', v)))
        self.move_panel.add_widget(
            ModernSlider("Delay (ms)", 50, 1000, 150, lambda v: setattr(STATE, 'scaffold_delay', v)))
        self.panels.append(self.move_panel)

        # 3. UTILITY PANEL
        self.utility = CheatPanel("Utility", 470, 80)
        self.utility.add_widget(ModuleRow("WS Tap", STATE, 'ws_tap_enabled'))
        self.utility.add_widget(ModuleRow("Spammer", STATE, 'spamming'))
        self.utility.add_widget(ModernSlider("Delay (ms)", 500, 5000, 2000, lambda v: setattr(STATE, 'spam_delay', v)))
        self.spam_input = QLineEdit()
        self.spam_input.setPlaceholderText("Spam Text...")
        self.spam_input.setStyleSheet(
            "background: rgba(0,0,0,100); color: white; border: 1px solid #444; border-radius: 3px; padding: 4px; font-family: Verdana; font-size: 10px;")
        self.spam_input.textChanged.connect(lambda t: setattr(STATE, 'spam_msg', t))
        self.utility.add_widget(self.spam_input)
        self.panels.append(self.utility)

        # 4. SETTINGS / CUSTOMIZATION
        self.settings = CheatPanel("Settings", 680, 80)

        self.settings.add_widget(ModuleRow("Rainbow HUD", STATE, 'rainbow_mode'))

        # Color Sliders
        self.settings.add_widget(QLabel("Custom Theme (R/G/B):"))
        self.r_slider = ModernSlider("Red", 0, 255, 0, self.update_theme)
        self.g_slider = ModernSlider("Green", 0, 255, 168, self.update_theme)
        self.b_slider = ModernSlider("Blue", 0, 255, 255, self.update_theme)

        self.settings.add_widget(self.r_slider)
        self.settings.add_widget(self.g_slider)
        self.settings.add_widget(self.b_slider)

        self.exit_btn = QPushButton("Destruct")
        self.exit_btn.setFont(QFont("Verdana", 9))
        self.exit_btn.setStyleSheet(
            "background-color: #aa0000; color: white; padding: 6px; border: none; border-radius: 3px;")
        self.exit_btn.clicked.connect(self.exit_app)
        self.settings.add_widget(self.exit_btn)
        self.panels.append(self.settings)

        # Connect Logic
        INPUT_SIGNALS.toggle_gui_signal.connect(self.toggle_ui)

        self.logic_thread = LogicThread()
        self.logic_thread.start()
        self.spam_thread = SpammerThread()
        self.spam_thread.start()

        self.array_list = ArrayList()
        self.set_visible(True)

    def update_theme(self, val=None):
        # Update state color from sliders
        r = self.r_slider.slider.value()
        g = self.g_slider.slider.value()
        b = self.b_slider.slider.value()
        STATE.theme_color = [r, g, b]

        # Trigger update on all UI elements
        INPUT_SIGNALS.update_style_signal.emit()

    def toggle_ui(self):
        STATE.gui_visible = not STATE.gui_visible
        self.set_visible(STATE.gui_visible)

    def set_visible(self, visible):
        for panel in self.panels:
            if visible:
                panel.show()
                panel.raise_()
            else:
                panel.hide()

    def exit_app(self):
        STATE.clicking = False
        STATE.spamming = False
        STATE.scaffold = False
        QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    client = PolusClient()
    sys.exit(app.exec())