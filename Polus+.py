import sys, time, threading, random, math, json, os
from PyQt6.QtCore import Qt, QPoint, QTimer, pyqtSignal, QObject, QRect
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
                             QTabWidget, QCheckBox, QLineEdit, QFrame, QSlider, QSpinBox,
                             QGraphicsDropShadowEffect, QColorDialog, QComboBox, QScrollArea)
from PyQt6.QtGui import QColor, QFont, QMouseEvent
from pynput.mouse import Button, Controller as MouseController, Listener as MouseListener
from pynput.keyboard import Controller as KeyboardController, Listener as KeyboardListener, Key

# --- THEMES DICTIONARY ---
THEMES = {
    "Default Blue": {"theme": [0, 102, 204], "bg": [17, 17, 17], "frame": [38, 38, 38], "text": [238, 238, 238]},
    "Hacker Green": {"theme": [0, 255, 0], "bg": [5, 10, 5], "frame": [15, 25, 15], "text": [0, 255, 0]},
    "Crimson Red": {"theme": [220, 20, 60], "bg": [15, 10, 10], "frame": [30, 20, 20], "text": [255, 200, 200]},
    "Light Mode": {"theme": [0, 102, 204], "bg": [240, 240, 240], "frame": [210, 210, 210], "text": [20, 20, 20]},
    "Purple / Pink": {"theme": [200, 0, 255], "bg": [15, 10, 20], "frame": [35, 20, 45], "text": [240, 220, 255]}
}


# --- GLOBAL CONFIGURATION & STATE ---
class GlobalState:
    def __init__(self):
        # Master App State
        self.gui_visible = True
        self.gui_style = "Tabbed"
        self.binding_mode = None

        # Combat
        self.clicking = False
        self.left_click = True
        self.cps = 12
        self.random_var = 5
        self.extra_random_offset = 0
        self.clicks_done = 0
        self.only_on_hold = False
        self.mouse_held = False
        self.weapon_only = False
        self.current_slot = 1

        self.autoblock_enabled = False
        self.autoblock_interval = 5

        # Movement / Scaffold / Strafe
        self.scaffold = False
        self.scaffold_turn = 600
        self.scaffold_pitch = 100
        self.scaffold_delay = 150

        self.s2s_enabled = False
        self.s2s_only_clicking = True
        self.s2s_duration = 50
        self.s2s_interval = 200

        # Utility
        self.ws_tap_enabled = False
        self.spamming = False
        self.spam_msg = "Polus+ on top!"
        self.spam_delay = 2000

        # Theme & Customization Base Defaults
        self.theme_color = [0, 102, 204]
        self.bg_color = [17, 17, 17]
        self.frame_color = [38, 38, 38]
        self.text_color = [238, 238, 238]

        # Dynamic Theme Features
        self.rainbow_gui = False
        self.rainbow_arraylist = False
        self.monochrome_rainbow = False
        self.arraylist_glow = True

        self.load_config()

    def load_config(self):
        if os.path.exists("polus_config.json"):
            try:
                with open("polus_config.json", "r") as f:
                    data = json.load(f)
                    for k, v in data.items():
                        if hasattr(self, k): setattr(self, k, v)
            except Exception as e:
                print("Failed to load config:", e)
        else:
            self.save_config()

    def save_config(self):
        data = {
            "gui_style": self.gui_style,
            "cps": self.cps, "random_var": self.random_var, "autoblock_interval": self.autoblock_interval,
            "scaffold_turn": self.scaffold_turn, "scaffold_pitch": self.scaffold_pitch,
            "scaffold_delay": self.scaffold_delay,
            "s2s_duration": self.s2s_duration, "s2s_interval": self.s2s_interval,
            "spam_delay": self.spam_delay, "spam_msg": self.spam_msg,
            "theme_color": self.theme_color, "bg_color": self.bg_color, "frame_color": self.frame_color,
            "text_color": self.text_color,
            "rainbow_gui": self.rainbow_gui, "rainbow_arraylist": self.rainbow_arraylist,
            "monochrome_rainbow": self.monochrome_rainbow, "arraylist_glow": self.arraylist_glow
        }
        try:
            with open("polus_config.json", "w") as f:
                json.dump(data, f, indent=4)
        except:
            pass

    def apply_theme_preset(self, name):
        if name in THEMES:
            self.theme_color = THEMES[name]["theme"]
            self.bg_color = THEMES[name]["bg"]
            self.frame_color = THEMES[name]["frame"]
            self.text_color = THEMES[name]["text"]
            self.save_config()

    def get_qcolor(self):
        return QColor(*self.theme_color)


STATE = GlobalState()
mouse = MouseController()
keyboard = KeyboardController()


# --- HELPER DYNAMIC COLOR ENGINE ---
def get_dynamic_color(is_gui=False):
    if is_gui and not STATE.rainbow_gui: return STATE.get_qcolor()
    if not is_gui and not STATE.rainbow_arraylist: return STATE.get_qcolor()
    t = time.time()
    if STATE.monochrome_rainbow:
        val = 0.3 + (((math.sin(t * 3) + 1) / 2) * 0.5)
        c = int(val * 255)
        return QColor(c, c, c)
    return QColor.fromHslF((t * 0.5) % 1.0, 0.9, 0.6)


# --- SIGNALS FOR THREAD-SAFE GUI UPDATES ---
class MasterSignals(QObject):
    toggle_gui = pyqtSignal()
    switch_gui_mode = pyqtSignal(str)
    update_bind_label = pyqtSignal(object, str)
    execute_func = pyqtSignal(object)
    update_style = pyqtSignal()


SIGNALS = MasterSignals()


# --- WORKER THREADS ---
class LogicThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True

    def run(self):
        while self.running:
            if STATE.gui_visible:
                time.sleep(0.1);
                continue

            # SCAFFOLD
            if STATE.scaffold:
                mouse.move(STATE.scaffold_turn, STATE.scaffold_pitch)
                time.sleep(0.01)
                mouse.press(Button.right);
                time.sleep(0.02);
                mouse.release(Button.right)
                time.sleep(0.01)
                mouse.move(-STATE.scaffold_turn, -STATE.scaffold_pitch)
                time.sleep(STATE.scaffold_delay / 1000.0)

            # HUMANIZED AUTOCLICKER
            elif STATE.clicking:
                if STATE.weapon_only and STATE.current_slot not in [1, 3]:
                    time.sleep(0.01);
                    continue

                should_click = True
                if STATE.only_on_hold and not STATE.mouse_held: should_click = False

                if should_click:
                    start_t = time.perf_counter()
                    btn = Button.left if STATE.left_click else Button.right
                    orig_pos = mouse.position

                    if STATE.extra_random_offset > 0:
                        off = STATE.extra_random_offset
                        mouse.position = (
                        orig_pos[0] + random.randint(-off, off), orig_pos[1] + random.randint(-off, off))

                    # The actual hardware click duration
                    mouse.press(btn);
                    time.sleep(random.uniform(0.002, 0.008));
                    mouse.release(btn)
                    if STATE.extra_random_offset > 0: mouse.position = orig_pos

                    STATE.clicks_done += 1
                    if STATE.autoblock_enabled and btn == Button.left and STATE.clicks_done % max(1,
                                                                                                  STATE.autoblock_interval) == 0:
                        mouse.press(Button.right);
                        time.sleep(random.uniform(0.01, 0.02));
                        mouse.release(Button.right)

                    elapsed = time.perf_counter() - start_t
                    target_delay = 1.0 / max(1, STATE.cps)

                    # Advanced Humanization Math (Gaussian distribution)
                    std_dev = target_delay * (STATE.random_var * 0.03)  # Up to 30% standard deviation based on slider
                    delay = random.gauss(target_delay, std_dev)

                    # 1. Micro-stutters (Simulates finger hesitation/fatigue - 4% chance)
                    if random.random() < 0.04:
                        delay += random.uniform(0.015, 0.05)

                    # 2. Micro-bursts (Simulates accidental double click cadence - 3% chance)
                    if random.random() < 0.03:
                        delay *= random.uniform(0.5, 0.8)

                    # Strictly clamp limits so it doesn't get impossibly fast or slow
                    min_delay = 1.0 / (STATE.cps + 6)
                    max_delay = 1.0 / max(1, STATE.cps - 4)
                    delay = max(min_delay, min(max_delay, delay))

                    sleep_time = delay - elapsed
                    if sleep_time > 0: time.sleep(sleep_time)
                else:
                    time.sleep(0.01)
            else:
                time.sleep(0.01)


class StrafeThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True

    def run(self):
        while self.running:
            if STATE.gui_visible: time.sleep(0.1); continue
            if STATE.s2s_enabled:
                if STATE.s2s_only_clicking and not STATE.mouse_held: time.sleep(0.05); continue
                keyboard.press('a');
                time.sleep(STATE.s2s_duration / 1000.0);
                keyboard.release('a')
                time.sleep(STATE.s2s_interval / 1000.0)
                if STATE.s2s_only_clicking and not STATE.mouse_held: continue
                keyboard.press('d');
                time.sleep(STATE.s2s_duration / 1000.0);
                keyboard.release('d')
                time.sleep(STATE.s2s_interval / 1000.0)
            else:
                time.sleep(0.1)


class SpammerThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True

    def run(self):
        while self.running:
            if STATE.spamming and not STATE.gui_visible:
                keyboard.press('t');
                keyboard.release('t');
                time.sleep(0.05)
                keyboard.type(STATE.spam_msg);
                time.sleep(0.05)
                keyboard.press(Key.enter);
                keyboard.release(Key.enter)
                time.sleep(STATE.spam_delay / 1000.0)
            else:
                time.sleep(0.1)


# --- INPUT MANAGER ---
class InputManager:
    def __init__(self):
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
                SIGNALS.update_bind_label.emit(ui_button, "None")
            else:
                keys_to_remove = [k for k, v in self.binds.items() if v == target_callback]
                for k in keys_to_remove: del self.binds[k]
                self.binds[key] = target_callback
                name = key.char.upper() if hasattr(key, 'char') else str(key).replace("Key.", "").upper()
                SIGNALS.update_bind_label.emit(ui_button, name)
            STATE.binding_mode = None
            return

        if key == Key.shift_r: SIGNALS.toggle_gui.emit(); return
        if key in self.binds: SIGNALS.execute_func.emit(self.binds[key])

    def on_click(self, x, y, button, pressed):
        if button == Button.left: STATE.mouse_held = pressed
        if button == Button.left and pressed and STATE.ws_tap_enabled and not STATE.gui_visible:
            threading.Thread(target=self.do_ws_tap, daemon=True).start()

    def do_ws_tap(self):
        time.sleep(0.03);
        keyboard.press('s');
        time.sleep(0.02);
        keyboard.release('s')
        keyboard.press('w');
        time.sleep(0.08);
        keyboard.release('w')


INPUT_MNGR = InputManager()


# =====================================================================
# UI COMPONENTS (TABBED STYLE)
# =====================================================================
class Tab_BindButton(QPushButton):
    def __init__(self, toggle_func):
        super().__init__("[Bind]")
        self.toggle_func = toggle_func
        self.setFixedSize(60, 24)
        self.clicked.connect(self.start_binding)
        SIGNALS.update_bind_label.connect(self.update_text)
        self.update_appearance()

    def update_appearance(self):
        bg = "#{:02x}{:02x}{:02x}".format(*STATE.frame_color)
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        self.setStyleSheet(
            f"QPushButton {{ background-color: {bg}; font-size: 11px; padding: 0px; color: {txt}; border: 1px solid #555; }} QPushButton:hover {{ background-color: #555; }}")

    def start_binding(self):
        self.setText("...")
        self.setStyleSheet("QPushButton { background-color: #666; font-size: 11px; padding: 0px; color: #fff; }")
        STATE.binding_mode = (self.toggle_func, self)

    def update_text(self, widget, text):
        if widget == self:
            self.setText(f"[{text}]")
            self.update_appearance()


class Tab_Toggle(QWidget):
    def __init__(self, text, attr_name, callback=None):
        super().__init__()
        self.attr_name = attr_name
        self.callback = callback
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 5)
        self.checkbox = QCheckBox(text)
        self.checkbox.setChecked(getattr(STATE, attr_name))
        self.checkbox.toggled.connect(self.on_toggle)
        self.bind_btn = Tab_BindButton(self.toggle_external)
        layout.addWidget(self.checkbox)
        layout.addStretch()
        layout.addWidget(self.bind_btn)

    def on_toggle(self, checked):
        setattr(STATE, self.attr_name, checked)
        if self.callback: self.callback(checked)

    def toggle_external(self):
        self.checkbox.setChecked(not getattr(STATE, self.attr_name))


class Tab_Slider(QWidget):
    def __init__(self, label_text, min_val, max_val, init_val, callback):
        super().__init__()
        self.callback = callback
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 5)
        self.label = QLabel(label_text)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(min_val, max_val)
        self.slider.setValue(init_val)
        self.spinbox = QSpinBox()
        self.spinbox.setRange(min_val, max_val)
        self.spinbox.setValue(init_val)
        self.slider.valueChanged.connect(self.spinbox.setValue)
        self.spinbox.valueChanged.connect(self.slider.setValue)
        self.spinbox.valueChanged.connect(self.on_change)
        layout.addWidget(self.label)
        layout.addWidget(self.slider)
        layout.addWidget(self.spinbox)

    def on_change(self, val):
        self.callback(val)


class Tab_ColorPicker(QWidget):
    def __init__(self, label_text, state_attr):
        super().__init__()
        self.state_attr = state_attr
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 5)
        self.label = QLabel(label_text)
        self.btn = QPushButton("Pick Color")
        self.btn.clicked.connect(self.pick_color)
        layout.addWidget(self.label)
        layout.addStretch()
        layout.addWidget(self.btn)

    def pick_color(self):
        current = getattr(STATE, self.state_attr)
        color = QColorDialog.getColor(QColor(*current), self, f"Select Color")
        if color.isValid():
            setattr(STATE, self.state_attr, [color.red(), color.green(), color.blue()])
            SIGNALS.update_style.emit()


# =====================================================================
# UI COMPONENTS (PANEL STYLE)
# =====================================================================
class Panel_Slider(QWidget):
    def __init__(self, label_text, min_val, max_val, init_val, callback):
        super().__init__()
        self.callback = callback
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(5, 2, 5, 5)
        self.layout.setSpacing(2)
        self.label_row = QHBoxLayout()
        self.label = QLabel(label_text)
        self.label.setFont(QFont("Verdana", 8))
        self.val_label = QLabel(str(init_val))
        self.val_label.setFont(QFont("Verdana", 8))
        self.label_row.addWidget(self.label)
        self.label_row.addStretch()
        self.label_row.addWidget(self.val_label)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(min_val, max_val)
        self.slider.setValue(init_val)
        self.slider.valueChanged.connect(self.on_change)
        SIGNALS.update_style.connect(self.update_slider_style)
        self.layout.addLayout(self.label_row)
        self.layout.addWidget(self.slider)
        self.update_slider_style()

    def update_slider_style(self):
        c = get_dynamic_color(is_gui=True)
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        self.label.setStyleSheet(f"color: {txt};")
        self.val_label.setStyleSheet(f"color: {txt};")
        self.slider.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 4px; background: #333; border-radius: 2px; }} QSlider::handle:horizontal {{ background: {c.name()}; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px; }}")

    def on_change(self, val):
        self.val_label.setText(str(val))
        self.callback(val)


class Panel_ColorPicker(QWidget):
    def __init__(self, label_text, state_attr):
        super().__init__()
        self.state_attr = state_attr
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(5, 2, 5, 2)
        self.btn = QPushButton(label_text)
        self.btn.setFont(QFont("Verdana", 9))
        self.color_btn = QPushButton("Pick")
        self.color_btn.setFixedSize(40, 20)
        self.color_btn.clicked.connect(self.pick_color)
        SIGNALS.update_style.connect(self.update_style)
        self.layout.addWidget(self.btn)
        self.layout.addStretch()
        self.layout.addWidget(self.color_btn)
        self.update_style()

    def pick_color(self):
        current = getattr(STATE, self.state_attr)
        color = QColorDialog.getColor(QColor(*current), self, f"Select Color")
        if color.isValid():
            setattr(STATE, self.state_attr, [color.red(), color.green(), color.blue()])
            SIGNALS.update_style.emit()

    def update_style(self):
        c = get_dynamic_color(is_gui=True).name()
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        self.btn.setStyleSheet(f"text-align: left; color: {txt}; border: none; background: none;")
        self.color_btn.setStyleSheet(
            f"background-color: #222; color: {c}; border: 1px solid {c}; border-radius: 3px; font-family: Verdana; font-size: 9px;")


class Panel_BindButton(QPushButton):
    def __init__(self, toggle_func):
        super().__init__("[Bind]")
        self.toggle_func = toggle_func
        self.setFixedSize(50, 20)
        self.clicked.connect(self.start_binding)
        SIGNALS.update_bind_label.connect(self.update_text)
        SIGNALS.update_style.connect(self.update_style)
        self.update_style()

    def start_binding(self):
        self.setText("...")
        c = get_dynamic_color(is_gui=True).name()
        self.setStyleSheet(
            f"QPushButton {{ background-color: #222; color: {c}; border: 1px solid {c}; border-radius: 3px; font-family: Verdana; font-size: 9px; }}")
        STATE.binding_mode = (self.toggle_func, self)

    def update_style(self):
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        self.setStyleSheet(
            f"QPushButton {{ background-color: #222; color: {txt}; border: 1px solid #333; border-radius: 3px; font-family: Verdana; font-size: 9px; }} QPushButton:hover {{ border: 1px solid #555; }}")

    def update_text(self, widget, text):
        if widget == self:
            self.setText(f"[{text}]")
            self.update_style()


class Panel_ModuleRow(QWidget):
    def __init__(self, text, attr_name, callback=None):
        super().__init__()
        self.attr_name = attr_name
        self.callback = callback
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(5, 2, 5, 2)
        self.btn = QPushButton(text)
        self.btn.setCheckable(True)
        self.btn.setChecked(getattr(STATE, attr_name))
        self.btn.clicked.connect(self.on_toggle)
        self.btn.setFont(QFont("Verdana", 9))
        self.bind_btn = Panel_BindButton(self.toggle_external)
        SIGNALS.update_style.connect(self.update_style)
        self.layout.addWidget(self.btn)
        self.layout.addStretch()
        self.layout.addWidget(self.bind_btn)
        self.update_style()

    def on_toggle(self):
        val = self.btn.isChecked()
        setattr(STATE, self.attr_name, val)
        self.update_style()
        if self.callback: self.callback(val)

    def toggle_external(self):
        new_val = not getattr(STATE, self.attr_name)
        setattr(STATE, self.attr_name, new_val)
        self.btn.setChecked(new_val)
        self.update_style()
        if self.callback: self.callback(new_val)

    def update_style(self):
        c = get_dynamic_color(is_gui=True).name()
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        if self.btn.isChecked():
            self.btn.setStyleSheet(f"text-align: left; color: {c}; border: none; background: none; font-weight: bold;")
        else:
            self.btn.setStyleSheet(f"text-align: left; color: {txt}; border: none; background: none;")


class CheatPanel(QWidget):
    def __init__(self, title, x, y, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.move(x, y)
        self.setFixedWidth(200)

        SIGNALS.update_style.connect(self.update_header_style)
        self.dragging = False
        self.drag_pos = QPoint()

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # Header
        self.header = QFrame()
        self.header.setFixedHeight(35)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 10, 0)
        self.title_label = QLabel(title)
        self.title_label.setFont(QFont("Verdana", 11, QFont.Weight.Bold))
        self.toggle_btn = QPushButton("-")
        self.toggle_btn.setFixedSize(20, 20)
        self.toggle_btn.clicked.connect(self.toggle_content)
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.toggle_btn)

        # Content Frame
        self.content_frame = QFrame()
        frame_layout = QVBoxLayout(self.content_frame)
        frame_layout.setContentsMargins(0, 0, 0, 0)

        # Scroll Area embedded inside content frame
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setMaximumHeight(350)  # Stop panels from taking whole screen
        self.scroll_area.setStyleSheet("background: transparent; border: none;")

        self.scroll_widget = QWidget()
        self.scroll_widget.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(self.scroll_widget)
        self.content_layout.setContentsMargins(5, 10, 5, 10)
        self.content_layout.setSpacing(8)

        self.scroll_area.setWidget(self.scroll_widget)
        frame_layout.addWidget(self.scroll_area)

        self.main_layout.addWidget(self.header)
        self.main_layout.addWidget(self.content_frame)
        self.expanded = True
        self.update_header_style()

    def update_header_style(self):
        c = get_dynamic_color(is_gui=True).name()
        bg = "#{:02x}{:02x}{:02x}".format(*STATE.bg_color)
        frame = "#{:02x}{:02x}{:02x}".format(*STATE.frame_color)
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)

        self.header.setStyleSheet(
            f"QFrame {{ background-color: {frame}; border-top-left-radius: 6px; border-top-right-radius: 6px; border-bottom: 2px solid {c}; }}")
        self.title_label.setStyleSheet(f"color: {txt}; background: transparent;")
        self.toggle_btn.setStyleSheet(f"color: {txt}; border: none; font-weight: bold; background: transparent;")
        self.content_frame.setStyleSheet(
            f"background-color: {bg}; border-bottom-left-radius: 6px; border-bottom-right-radius: 6px;")

        # Custom slick scrollbar
        self.scroll_area.verticalScrollBar().setStyleSheet("""
            QScrollBar:vertical { border: none; background: rgba(0,0,0,50); width: 6px; border-radius: 3px; }
            QScrollBar::handle:vertical { background: #555; min-height: 20px; border-radius: 3px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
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


# =====================================================================
# OVERLAY: ARRAY LIST
# =====================================================================
class SharedArrayList(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        screen_geo = QApplication.primaryScreen().geometry()
        self.setFixedSize(300, 600)
        self.move(screen_geo.width() - 310, 100)
        self.layout = QVBoxLayout(self)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        self.layout.setSpacing(2)
        self.layout.setContentsMargins(0, 0, 10, 0)
        self.labels = {}
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_display)
        self.timer.start(50)
        self.show()

    def update_display(self):
        active_modules = []
        if STATE.clicking: active_modules.append("Autoclicker")
        if STATE.scaffold: active_modules.append("Scaffold")
        if STATE.s2s_enabled: active_modules.append("Side-to-Side")
        if STATE.ws_tap_enabled: active_modules.append("WS-Tap")
        if STATE.spamming: active_modules.append("Spammer")
        if STATE.weapon_only: active_modules.append("WeaponOnly")
        if STATE.autoblock_enabled: active_modules.append("AutoBlock")
        active_modules.sort(key=len, reverse=True)

        current_keys = list(self.labels.keys())
        for k in current_keys:
            if k not in active_modules:
                self.layout.removeWidget(self.labels[k])
                self.labels[k].deleteLater()
                del self.labels[k]

        color = get_dynamic_color(is_gui=False)
        for mod in active_modules:
            if mod not in self.labels:
                lbl = QLabel(mod)
                font_family = "Verdana" if STATE.gui_style == "Panel" else "Arial"
                lbl.setFont(QFont(font_family, 14, QFont.Weight.Bold))
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
                self.layout.addWidget(lbl)
                self.labels[mod] = lbl
            lbl_obj = self.labels[mod]
            lbl_obj.setStyleSheet(f"color: {color.name()}; background: transparent;")
            effect = lbl_obj.graphicsEffect()
            if STATE.arraylist_glow:
                if effect is None:
                    effect = QGraphicsDropShadowEffect()
                    effect.setBlurRadius(15);
                    effect.setOffset(0, 0)
                    lbl_obj.setGraphicsEffect(effect)
                effect.setColor(color)
                effect.setEnabled(True)
            else:
                if effect is not None: effect.setEnabled(False)


# =====================================================================
# GUI 1: TABBED INTERFACE
# =====================================================================
class PolusTabbedGUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAutoFillBackground(True)
        self.setFixedSize(600, 550)
        self.drag_position = QPoint()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.create_title_bar(main_layout)
        self.create_content_area(main_layout)

        SIGNALS.update_style.connect(self.apply_dynamic_style)
        self.apply_dynamic_style()

        self.gui_timer = QTimer(self)
        self.gui_timer.timeout.connect(self.check_dynamic_gui)
        self.gui_timer.start(100)

    def check_dynamic_gui(self):
        if STATE.rainbow_gui: self.apply_dynamic_style()

    def create_title_bar(self, parent_layout):
        self.title_bar = QFrame()
        self.title_bar.setFixedHeight(40)
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(15, 0, 10, 0)
        self.title_label = QLabel()
        self.title_label.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()

        close_btn = QPushButton("X")
        close_btn.setFixedSize(30, 30)
        close_btn.setStyleSheet(
            "QPushButton { background-color: transparent; color: #AAA; font-size: 16px; font-weight: bold; border: none; } QPushButton:hover { color: #FFF; background-color: #D32F2F; border-radius: 4px; }")
        close_btn.clicked.connect(self.exit_app)
        title_layout.addWidget(close_btn)
        parent_layout.addWidget(self.title_bar)

    def create_content_area(self, parent_layout):
        content_frame = QFrame()
        content_layout = QHBoxLayout(content_frame)
        content_layout.setContentsMargins(10, 10, 10, 10)

        self.tabs = QTabWidget()
        self.combat_tab = QWidget()
        self.movement_tab = QWidget()
        self.utility_tab = QWidget()
        self.render_tab = QWidget()

        self.tabs.addTab(self.combat_tab, "Combat")
        self.tabs.addTab(self.movement_tab, "Movement")
        self.tabs.addTab(self.utility_tab, "Utility")
        self.tabs.addTab(self.render_tab, "Settings / UI")

        content_layout.addWidget(self.tabs)
        parent_layout.addWidget(content_frame)

        self.setup_combat_tab()
        self.setup_movement_tab()
        self.setup_utility_tab()
        self.setup_render_tab()

    def setup_combat_tab(self):
        layout = QVBoxLayout(self.combat_tab)
        layout.addWidget(Tab_Toggle("Enable Autoclicker", 'clicking'))
        layout.addWidget(Tab_Slider("Target CPS:", 1, 25, STATE.cps, lambda v: setattr(STATE, 'cps', v)))
        layout.addWidget(Tab_Slider("Humanization Variance (Higher = More Random):", 0, 10, STATE.random_var,
                                    lambda v: setattr(STATE, 'random_var', v)))
        layout.addWidget(Tab_Toggle("Require Mouse Held", 'only_on_hold'))
        layout.addWidget(Tab_Toggle("Weapon Only (Forces slots 1/3 strictly)", 'weapon_only'))
        layout.addWidget(Tab_Toggle("Enable Autoblock", 'autoblock_enabled'))
        layout.addWidget(Tab_Slider("AutoBlock Interval (Hits):", 1, 20, STATE.autoblock_interval,
                                    lambda v: setattr(STATE, 'autoblock_interval', v)))
        layout.addStretch()

    def setup_movement_tab(self):
        layout = QVBoxLayout(self.movement_tab)
        scaffold_frame = QFrame()
        scaffold_layout = QVBoxLayout(scaffold_frame)
        scaffold_layout.addWidget(QLabel("<b>Scaffold Options</b>"))
        scaffold_layout.addWidget(Tab_Toggle("Enable Scaffold", 'scaffold'))
        scaffold_layout.addWidget(
            Tab_Slider("Snap Turn (px):", 100, 2000, STATE.scaffold_turn, lambda v: setattr(STATE, 'scaffold_turn', v)))
        scaffold_layout.addWidget(
            Tab_Slider("Pitch Down (px):", 0, 500, STATE.scaffold_pitch, lambda v: setattr(STATE, 'scaffold_pitch', v)))
        scaffold_layout.addWidget(Tab_Slider("Placement Delay (ms):", 50, 1000, STATE.scaffold_delay,
                                             lambda v: setattr(STATE, 'scaffold_delay', v)))
        layout.addWidget(scaffold_frame)

        s2s_frame = QFrame()
        s2s_frame.setStyleSheet("margin-top: 5px;")
        s2s_layout = QVBoxLayout(s2s_frame)
        s2s_layout.addWidget(QLabel("<b>Side-to-Side (AD Tap)</b>"))
        s2s_layout.addWidget(Tab_Toggle("Enable Side-to-Side", 's2s_enabled'))
        s2s_layout.addWidget(Tab_Toggle("Only when clicking (Mouse Held)", 's2s_only_clicking'))
        s2s_layout.addWidget(
            Tab_Slider("Hold Duration (ms):", 10, 500, STATE.s2s_duration, lambda v: setattr(STATE, 's2s_duration', v)))
        s2s_layout.addWidget(Tab_Slider("Interval Between Taps (ms):", 50, 1000, STATE.s2s_interval,
                                        lambda v: setattr(STATE, 's2s_interval', v)))
        layout.addWidget(s2s_frame)
        layout.addStretch()

    def setup_utility_tab(self):
        layout = QVBoxLayout(self.utility_tab)
        layout.addWidget(Tab_Toggle("Enable WS Tap (W-Tap)", 'ws_tap_enabled'))
        layout.addWidget(Tab_Toggle("Enable Spammer", 'spamming'))
        layout.addWidget(
            Tab_Slider("Spammer Delay (ms):", 500, 5000, STATE.spam_delay, lambda v: setattr(STATE, 'spam_delay', v)))

        spam_input = QLineEdit()
        spam_input.setText(STATE.spam_msg)
        spam_input.setPlaceholderText("Spam Text...")
        spam_input.textChanged.connect(lambda t: setattr(STATE, 'spam_msg', t))
        layout.addWidget(spam_input)
        layout.addStretch()

    def setup_render_tab(self):
        outer_layout = QVBoxLayout(self.render_tab)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        # Scroll Area Setup
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setStyleSheet("QScrollArea { background: transparent; }")

        scroll_widget = QWidget()
        scroll_widget.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(scroll_widget)

        top_hz = QHBoxLayout()
        switch_btn = QPushButton("Switch to Panel GUI")
        switch_btn.clicked.connect(lambda: SIGNALS.switch_gui_mode.emit("Panel"))
        save_btn = QPushButton("Save Config")
        save_btn.clicked.connect(STATE.save_config)
        top_hz.addWidget(switch_btn)
        top_hz.addWidget(save_btn)
        layout.addLayout(top_hz)

        theme_frame = QFrame()
        theme_frame.setStyleSheet("margin-top: 5px;")
        theme_layout = QVBoxLayout(theme_frame)
        theme_layout.addWidget(QLabel("<b>Preset Themes</b>"))

        self.preset_combo = QComboBox()
        self.preset_combo.addItems(list(THEMES.keys()) + ["Custom Profile"])
        self.preset_combo.currentTextChanged.connect(self.on_preset_changed)
        theme_layout.addWidget(self.preset_combo)

        theme_layout.addWidget(QLabel("<br><b>Full UI Customization</b>"))
        theme_layout.addWidget(Tab_ColorPicker("Accent Theme Color", 'theme_color'))
        theme_layout.addWidget(Tab_ColorPicker("Main Background Color", 'bg_color'))
        theme_layout.addWidget(Tab_ColorPicker("Frame/Panel Color", 'frame_color'))
        theme_layout.addWidget(Tab_ColorPicker("Main Text Color", 'text_color'))

        theme_layout.addWidget(QLabel("<br><b>Dynamic Coloring / Rendering</b>"))
        theme_layout.addWidget(Tab_Toggle("Rainbow GUI", 'rainbow_gui', lambda x: SIGNALS.update_style.emit()))
        theme_layout.addWidget(Tab_Toggle("Rainbow ArrayList", 'rainbow_arraylist'))
        theme_layout.addWidget(Tab_Toggle("Monochrome Rainbow Mode", 'monochrome_rainbow'))
        theme_layout.addWidget(Tab_Toggle("ArrayList Text Shadow (Glow)", 'arraylist_glow'))

        layout.addWidget(theme_frame)
        layout.addStretch()

        scroll_area.setWidget(scroll_widget)
        outer_layout.addWidget(scroll_area)

    def on_preset_changed(self, text):
        if text != "Custom Profile":
            STATE.apply_theme_preset(text)
            SIGNALS.update_style.emit()

    def apply_dynamic_style(self):
        c = get_dynamic_color(is_gui=True)
        r, g, b = c.red(), c.green(), c.blue()
        hr, hg, hb = max(0, r - 30), max(0, g - 30), max(0, b - 30)
        hex_base = f"#{r:02x}{g:02x}{b:02x}"
        hex_hover = f"#{hr:02x}{hg:02x}{hb:02x}"
        bg_hex = "#{:02x}{:02x}{:02x}".format(*STATE.bg_color)
        frame_hex = "#{:02x}{:02x}{:02x}".format(*STATE.frame_color)
        text_hex = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)

        self.title_label.setText(
            f"<span style='color: {text_hex};'>polus</span><span style='color: {hex_base};'>+</span>")
        self.setStyleSheet(f"""
            QWidget {{ color: {text_hex}; font-family: Arial; font-size: 13px; background-color: {bg_hex}; }}
            QFrame {{ background-color: transparent; }}
            QLabel {{ color: {text_hex}; background-color: transparent; }}
            QPushButton {{ background-color: {hex_base}; border: none; padding: 6px 12px; border-radius: 4px; font-weight: bold; color: #FFF; }}
            QPushButton:hover {{ background-color: {hex_hover}; }}
            QComboBox, QSpinBox, QLineEdit {{ background-color: {frame_hex}; color: {text_hex}; border: 1px solid #555; padding: 4px; border-radius: 4px; }}
            QSlider::groove:horizontal {{ height: 6px; background: {frame_hex}; border-radius: 3px; }}
            QSlider::handle:horizontal {{ background: {hex_base}; width: 14px; margin: -4px 0; border-radius: 7px; }}
            QTabWidget::pane {{ border: 1px solid #444; border-radius: 4px; background: {bg_hex}; }}
            QTabBar::tab {{ background: {frame_hex}; padding: 8px 15px; margin: 2px; border-top-left-radius: 4px; border-top-right-radius: 4px; }}
            QTabBar::tab:selected {{ background: {hex_base}; color: white; }}
            QCheckBox {{ padding: 4px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; background-color: {frame_hex}; border: 1px solid #555; border-radius: 4px; }}
            QCheckBox::indicator:checked {{ background-color: {hex_base}; border: 1px solid {hex_base}; image: none; }}
            QScrollBar:vertical {{ border: none; background: rgba(0, 0, 0, 50); width: 6px; border-radius: 3px; }}
            QScrollBar::handle:vertical {{ background: #666; min-height: 20px; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)
        self.title_bar.setStyleSheet(f"background-color: {frame_hex};")

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and self.title_bar.geometry().contains(event.pos()):
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.MouseButton.LeftButton and not self.drag_position.isNull():
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self.drag_position = QPoint()

    def exit_app(self):
        STATE.save_config()
        QApplication.quit()


# =====================================================================
# GUI 2: PANEL INTERFACE
# =====================================================================
class PolusPanelGUI(QObject):
    def __init__(self):
        super().__init__()
        self.panels = []

        # 1. COMBAT
        self.combat = CheatPanel("Combat", 50, 80)
        self.combat.add_widget(Panel_ModuleRow("Autoclicker", 'clicking'))
        self.combat.add_widget(Panel_Slider("CPS", 1, 20, STATE.cps, lambda v: setattr(STATE, 'cps', v)))
        self.combat.add_widget(
            Panel_Slider("Humanization Variance", 0, 10, STATE.random_var, lambda v: setattr(STATE, 'random_var', v)))
        self.combat.add_widget(Panel_ModuleRow("Only on Hold", 'only_on_hold'))
        self.combat.add_widget(Panel_ModuleRow("Weapon Only", 'weapon_only'))
        self.combat.add_widget(Panel_ModuleRow("AutoBlock", 'autoblock_enabled'))
        self.combat.add_widget(Panel_Slider("Block Interval", 1, 20, STATE.autoblock_interval,
                                            lambda v: setattr(STATE, 'autoblock_interval', v)))
        self.panels.append(self.combat)

        # 2. MOVEMENT
        self.move_panel = CheatPanel("Movement", 270, 80)
        self.move_panel.add_widget(Panel_ModuleRow("Scaffold", 'scaffold'))
        self.move_panel.add_widget(
            Panel_Slider("Turn (px)", 100, 2000, STATE.scaffold_turn, lambda v: setattr(STATE, 'scaffold_turn', v)))
        self.move_panel.add_widget(
            Panel_Slider("Pitch (px)", 0, 500, STATE.scaffold_pitch, lambda v: setattr(STATE, 'scaffold_pitch', v)))
        self.move_panel.add_widget(
            Panel_Slider("Delay (ms)", 50, 1000, STATE.scaffold_delay, lambda v: setattr(STATE, 'scaffold_delay', v)))
        self.move_panel.add_widget(Panel_ModuleRow("AD Strafe", 's2s_enabled'))
        self.panels.append(self.move_panel)

        # 3. UTILITY
        self.utility = CheatPanel("Utility", 490, 80)
        self.utility.add_widget(Panel_ModuleRow("WS Tap", 'ws_tap_enabled'))
        self.utility.add_widget(Panel_ModuleRow("Spammer", 'spamming'))
        self.utility.add_widget(
            Panel_Slider("Delay (ms)", 500, 5000, STATE.spam_delay, lambda v: setattr(STATE, 'spam_delay', v)))
        self.spam_input = QLineEdit()
        self.spam_input.setText(STATE.spam_msg)
        self.spam_input.textChanged.connect(lambda t: setattr(STATE, 'spam_msg', t))
        self.utility.add_widget(self.spam_input)
        self.panels.append(self.utility)

        # 4. SETTINGS
        self.settings = CheatPanel("Settings", 710, 80)
        switch_btn = QPushButton("Switch to Tabbed GUI")
        switch_btn.setStyleSheet(
            "background-color: #333; color: white; padding: 6px; border: 1px solid #555; border-radius: 3px;")
        switch_btn.clicked.connect(lambda: SIGNALS.switch_gui_mode.emit("Tabbed"))
        self.settings.add_widget(switch_btn)

        save_btn = QPushButton("Save Config")
        save_btn.setStyleSheet(
            "background-color: #4CAF50; color: white; padding: 6px; border: none; border-radius: 3px;")
        save_btn.clicked.connect(STATE.save_config)
        self.settings.add_widget(save_btn)

        self.preset_combo = QComboBox()
        self.preset_combo.addItems(list(THEMES.keys()) + ["Custom Profile"])
        self.preset_combo.currentTextChanged.connect(self.on_preset_changed)
        self.settings.add_widget(self.preset_combo)

        self.settings.add_widget(Panel_ModuleRow("Rainbow Menu", 'rainbow_gui', lambda x: SIGNALS.update_style.emit()))
        self.settings.add_widget(Panel_ModuleRow("Rainbow Overlay", 'rainbow_arraylist'))

        self.settings.add_widget(
            QLabel("<span style='color:#ccc; font-family: Verdana; font-size: 10px;'>Theme Colors:</span>"))
        self.settings.add_widget(Panel_ColorPicker("Accent Color", 'theme_color'))
        self.settings.add_widget(Panel_ColorPicker("Background", 'bg_color'))
        self.settings.add_widget(Panel_ColorPicker("Frame Color", 'frame_color'))
        self.settings.add_widget(Panel_ColorPicker("Text Color", 'text_color'))

        self.panels.append(self.settings)

        self.gui_timer = QTimer(self)
        self.gui_timer.timeout.connect(self.check_dynamic)
        self.gui_timer.start(100)

        SIGNALS.update_style.connect(self.update_spam_input_style)
        self.update_spam_input_style()

    def on_preset_changed(self, text):
        if text != "Custom Profile":
            STATE.apply_theme_preset(text)
            SIGNALS.update_style.emit()

    def update_spam_input_style(self):
        bg = "#{:02x}{:02x}{:02x}".format(*STATE.bg_color)
        txt = "#{:02x}{:02x}{:02x}".format(*STATE.text_color)
        self.spam_input.setStyleSheet(
            f"background: {bg}; color: {txt}; border: 1px solid #444; border-radius: 3px; padding: 4px; font-family: Verdana; font-size: 10px;")
        self.preset_combo.setStyleSheet(
            f"background: {bg}; color: {txt}; border: 1px solid #444; border-radius: 3px; padding: 4px; font-family: Verdana; font-size: 10px;")

    def check_dynamic(self):
        if STATE.rainbow_gui: SIGNALS.update_style.emit()

    def show(self):
        for p in self.panels: p.show(); p.raise_()

    def hide(self):
        for p in self.panels: p.hide()

    def destroy(self):
        for p in self.panels: p.deleteLater()
        self.gui_timer.stop()
        self.deleteLater()


# =====================================================================
# MAIN CONTROLLER
# =====================================================================
class AppController(QObject):
    def __init__(self):
        super().__init__()
        self.current_gui = None
        self.array_list = SharedArrayList()

        SIGNALS.execute_func.connect(lambda f: f())
        SIGNALS.toggle_gui.connect(self.toggle_gui)
        SIGNALS.switch_gui_mode.connect(self.switch_gui)

        self.logic_thread = LogicThread();
        self.logic_thread.start()
        self.strafe_thread = StrafeThread();
        self.strafe_thread.start()
        self.spam_thread = SpammerThread();
        self.spam_thread.start()

        self.switch_gui(STATE.gui_style)

    def switch_gui(self, style):
        STATE.gui_style = style
        STATE.save_config()
        if self.current_gui is not None:
            if isinstance(self.current_gui, PolusPanelGUI):
                self.current_gui.destroy()
            else:
                self.current_gui.deleteLater()

        if style == "Tabbed":
            self.current_gui = PolusTabbedGUI()
        elif style == "Panel":
            self.current_gui = PolusPanelGUI()

        if STATE.gui_visible:
            self.current_gui.show()
        else:
            self.current_gui.hide()

    def force_mouse_lock(self, cx, cy):
        end = time.time() + 1.0
        while time.time() < end:
            mouse.position = (cx, cy)
            time.sleep(0.01)

    def toggle_gui(self):
        STATE.gui_visible = not STATE.gui_visible
        if STATE.gui_visible:
            # Setup GUI Location for Mouse Center Tracking
            if isinstance(self.current_gui, PolusTabbedGUI):
                cx = self.current_gui.x() + (self.current_gui.width() // 2)
                cy = self.current_gui.y() + (self.current_gui.height() // 2)
            else:
                p = self.current_gui.panels[0]
                cx = p.x() + (p.width() // 2)
                cy = p.y() + 100

            # Start strict 1-second mouse lock loop to position
            threading.Thread(target=self.force_mouse_lock, args=(cx, cy), daemon=True).start()

            self.current_gui.show()
            if isinstance(self.current_gui, PolusTabbedGUI):
                self.current_gui.raise_()
                self.current_gui.activateWindow()
        else:
            STATE.save_config()
            self.current_gui.hide()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    controller = AppController()
    sys.exit(app.exec())