import sys, time, threading, random, math
from PyQt6.QtCore import Qt, QPoint, QTimer, pyqtSignal, QObject, QPropertyAnimation, QRect, QEasingCurve
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
                             QTabWidget, QCheckBox, QLineEdit, QFrame, QSlider, QSpinBox, QGraphicsDropShadowEffect)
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
        self.autoblock_enabled = False  # Added Autoblock

        # Movement / Scaffold / Side-to-Side
        self.scaffold = False
        self.scaffold_turn = 600
        self.scaffold_pitch = 100
        self.scaffold_delay = 150

        self.s2s_enabled = False
        self.s2s_only_clicking = True
        self.s2s_duration = 50  # How long A/D is held down
        self.s2s_interval = 200  # How long it waits between A/D taps

        # Utility
        self.ws_tap_enabled = False

        # Visuals / Customization
        self.gui_visible = True
        self.binding_mode = None

        # Theme
        self.theme_color = [0, 102, 204]
        self.rainbow_gui = False
        self.rainbow_arraylist = False
        self.monochrome_rainbow = False
        self.arraylist_glow = True

    def get_qcolor(self):
        return QColor(self.theme_color[0], self.theme_color[1], self.theme_color[2])


STATE = GlobalState()
mouse = MouseController()
keyboard = KeyboardController()


# --- HELPER DYNAMIC COLOR ENGINE ---
def get_dynamic_color(is_gui=False):
    if is_gui and not STATE.rainbow_gui:
        return STATE.get_qcolor()
    if not is_gui and not STATE.rainbow_arraylist:
        return STATE.get_qcolor()

    t = time.time()
    if STATE.monochrome_rainbow:
        val = (math.sin(t * 3) + 1) / 2
        val = 0.3 + (val * 0.5)
        c = int(val * 255)
        return QColor(c, c, c)
    else:
        hue = (t * 0.5) % 1.0
        return QColor.fromHslF(hue, 0.9, 0.6)


# --- SIGNALS FOR THREAD-SAFE GUI UPDATES ---
class ThreadSignals(QObject):
    toggle_gui = pyqtSignal()
    update_bind_label = pyqtSignal(object, str)
    execute_func = pyqtSignal(object)
    update_style = pyqtSignal()


SIGNALS = ThreadSignals()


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
                mouse.move(STATE.scaffold_turn, STATE.scaffold_pitch)
                time.sleep(0.01)
                mouse.press(Button.right)
                time.sleep(0.02)
                mouse.release(Button.right)
                time.sleep(0.01)
                mouse.move(-STATE.scaffold_turn, -STATE.scaffold_pitch)
                time.sleep(STATE.scaffold_delay / 1000.0)

            # --- AUTOCLICKER LOGIC ---
            elif STATE.clicking:
                should_click = True
                if STATE.only_on_hold and not STATE.mouse_held: should_click = False
                if STATE.weapon_only and STATE.current_slot not in [1, 3]: should_click = False

                if should_click:
                    start_t = time.perf_counter()
                    btn = Button.left if STATE.left_click else Button.right
                    orig_pos = mouse.position

                    if STATE.extra_random_offset > 0:
                        off = STATE.extra_random_offset
                        mouse.position = (orig_pos[0] + random.randint(-off, off),
                                          orig_pos[1] + random.randint(-off, off))

                    mouse.press(btn)
                    time.sleep(random.uniform(0.002, 0.008))
                    mouse.release(btn)

                    if STATE.extra_random_offset > 0:
                        mouse.position = orig_pos

                    STATE.clicks_done += 1

                    # Autoblock Feature
                    if STATE.autoblock_enabled and btn == Button.left and STATE.clicks_done % 5 == 0:
                        mouse.press(Button.right)
                        time.sleep(random.uniform(0.01, 0.02))  # Split second right click
                        mouse.release(Button.right)

                    # Calculate exact precise sleep needed to hit the target CPS
                    elapsed = time.perf_counter() - start_t
                    target_delay = 1.0 / max(1, STATE.cps)
                    variance = (random.uniform(-STATE.random_var, STATE.random_var) / 100.0) * target_delay

                    sleep_time = (target_delay + variance) - elapsed
                    if sleep_time > 0:
                        time.sleep(sleep_time)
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
            if STATE.gui_visible:
                time.sleep(0.1)
                continue

            if STATE.s2s_enabled:
                if STATE.s2s_only_clicking and not STATE.mouse_held:
                    time.sleep(0.05)
                    continue

                # Tap A for duration
                keyboard.press('a')
                time.sleep(STATE.s2s_duration / 1000.0)
                keyboard.release('a')

                time.sleep(STATE.s2s_interval / 1000.0)

                if STATE.s2s_only_clicking and not STATE.mouse_held:
                    continue

                # Tap D for duration
                keyboard.press('d')
                time.sleep(STATE.s2s_duration / 1000.0)
                keyboard.release('d')

                time.sleep(STATE.s2s_interval / 1000.0)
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

        if key == Key.shift_r:
            SIGNALS.toggle_gui.emit()
            return

        if key in self.binds:
            SIGNALS.execute_func.emit(self.binds[key])

    def on_click(self, x, y, button, pressed):
        if button == Button.left: STATE.mouse_held = pressed
        if button == Button.left and pressed and STATE.ws_tap_enabled and not STATE.gui_visible:
            threading.Thread(target=self.do_ws_tap, daemon=True).start()

    def do_ws_tap(self):
        time.sleep(0.03)
        keyboard.press('s')
        time.sleep(0.02)
        keyboard.release('s')
        keyboard.press('w')
        time.sleep(0.08)
        keyboard.release('w')


INPUT_MNGR = InputManager()


# --- UI COMPONENTS ---
class UI_BindButton(QPushButton):
    def __init__(self, toggle_func):
        super().__init__("[Bind]")
        self.toggle_func = toggle_func
        self.setFixedSize(60, 24)
        self.setStyleSheet(
            "QPushButton { background-color: #444; font-size: 11px; padding: 0px; } QPushButton:hover { background-color: #555; }")
        self.clicked.connect(self.start_binding)
        SIGNALS.update_bind_label.connect(self.update_text)

    def start_binding(self):
        self.setText("...")
        self.setStyleSheet("QPushButton { background-color: #666; font-size: 11px; padding: 0px; color: #fff; }")
        STATE.binding_mode = (self.toggle_func, self)

    def update_text(self, widget, text):
        if widget == self:
            self.setText(f"[{text}]")
            self.setStyleSheet(
                "QPushButton { background-color: #444; font-size: 11px; padding: 0px; } QPushButton:hover { background-color: #555; }")


class UI_Toggle(QWidget):
    def __init__(self, text, state_obj, attr_name, callback=None):
        super().__init__()
        self.state_obj = state_obj
        self.attr_name = attr_name
        self.callback = callback

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 5)

        self.checkbox = QCheckBox(text)
        self.checkbox.setChecked(getattr(state_obj, attr_name))
        self.checkbox.toggled.connect(self.on_toggle)

        self.bind_btn = UI_BindButton(self.toggle_external)

        layout.addWidget(self.checkbox)
        layout.addStretch()
        layout.addWidget(self.bind_btn)

    def on_toggle(self, checked):
        setattr(self.state_obj, self.attr_name, checked)
        if self.callback: self.callback(checked)

    def toggle_external(self):
        new_val = not getattr(self.state_obj, self.attr_name)
        self.checkbox.setChecked(new_val)


class UI_Slider(QWidget):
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


# --- ARRAY LIST OVERLAY ---
class ArrayList(QWidget):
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
                # Forced strict matching Arial font
                lbl.setFont(QFont("Arial", 14, QFont.Weight.Bold))
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
                self.layout.addWidget(lbl)
                self.labels[mod] = lbl

            lbl_obj = self.labels[mod]
            lbl_obj.setStyleSheet(f"color: {color.name()}; background: transparent;")

            # Apply or Remove Drop Shadow based on Toggle
            effect = lbl_obj.graphicsEffect()
            if STATE.arraylist_glow:
                if effect is None:
                    effect = QGraphicsDropShadowEffect()
                    effect.setBlurRadius(15)
                    effect.setOffset(0, 0)
                    lbl_obj.setGraphicsEffect(effect)
                effect.setColor(color)
                effect.setEnabled(True)
            else:
                if effect is not None:
                    effect.setEnabled(False)


# --- MAIN GUI APP ---
class PolusXApp(QWidget):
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

        # Thread-safe connections
        SIGNALS.execute_func.connect(lambda f: f())
        SIGNALS.toggle_gui.connect(self.toggle_visibility)
        SIGNALS.update_style.connect(self.apply_dynamic_style)

        self.apply_dynamic_style()

        # Dynamic GUI Color Timer
        self.gui_timer = QTimer()
        self.gui_timer.timeout.connect(self.check_dynamic_gui)
        self.gui_timer.start(100)

        # Start background components
        self.logic_thread = LogicThread()
        self.logic_thread.start()
        self.strafe_thread = StrafeThread()
        self.strafe_thread.start()
        self.array_list = ArrayList()

        # Intro animation
        self.fade_animation = QPropertyAnimation(self, b'geometry')
        self.fade_animation.setDuration(800)
        self.fade_animation.setEasingCurve(QEasingCurve.Type.OutQuad)
        self.fade_animation.setStartValue(QRect(700, 300, 0, 0))
        self.fade_animation.setEndValue(QRect(700, 300, self.width(), self.height()))
        self.fade_animation.start()

    def check_dynamic_gui(self):
        if STATE.rainbow_gui:
            self.apply_dynamic_style()

    def create_title_bar(self, parent_layout):
        self.title_bar = QFrame()
        self.title_bar.setStyleSheet("background-color: #1A1A1A;")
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
            "QPushButton { background-color: transparent; color: #AAA; font-size: 16px; font-weight: bold; border: none; } "
            "QPushButton:hover { color: #FFF; background-color: #D32F2F; border-radius: 4px; }")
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
        self.tabs.addTab(self.render_tab, "Render")

        content_layout.addWidget(self.tabs)
        parent_layout.addWidget(content_frame)

        self.setup_combat_tab()
        self.setup_movement_tab()
        self.setup_utility_tab()
        self.setup_render_tab()

    def setup_combat_tab(self):
        layout = QVBoxLayout(self.combat_tab)
        layout.addWidget(UI_Toggle("Enable Autoclicker", STATE, 'clicking'))
        layout.addWidget(UI_Slider("Target CPS:", 1, 25, STATE.cps, lambda v: setattr(STATE, 'cps', v)))
        layout.addWidget(
            UI_Slider("Randomness Variation:", 0, 10, STATE.random_var, lambda v: setattr(STATE, 'random_var', v)))
        layout.addWidget(UI_Toggle("Require Mouse Held", STATE, 'only_on_hold'))
        layout.addWidget(UI_Toggle("Weapon Only (Slots 1/3)", STATE, 'weapon_only'))
        layout.addWidget(UI_Toggle("Enable Autoblock (Right-click every 5 hits)", STATE, 'autoblock_enabled'))
        layout.addStretch()

    def setup_movement_tab(self):
        layout = QVBoxLayout(self.movement_tab)

        # Scaffold Group
        scaffold_frame = QFrame()
        scaffold_frame.setStyleSheet("background-color: #262626; border-radius: 6px; padding: 5px;")
        scaffold_layout = QVBoxLayout(scaffold_frame)
        scaffold_layout.addWidget(QLabel("<b>Scaffold Options</b>"))
        scaffold_layout.addWidget(UI_Toggle("Enable Scaffold", STATE, 'scaffold'))
        scaffold_layout.addWidget(
            UI_Slider("Snap Turn (px):", 100, 2000, STATE.scaffold_turn, lambda v: setattr(STATE, 'scaffold_turn', v)))
        scaffold_layout.addWidget(
            UI_Slider("Pitch Down (px):", 0, 500, STATE.scaffold_pitch, lambda v: setattr(STATE, 'scaffold_pitch', v)))
        scaffold_layout.addWidget(UI_Slider("Placement Delay (ms):", 50, 1000, STATE.scaffold_delay,
                                            lambda v: setattr(STATE, 'scaffold_delay', v)))
        layout.addWidget(scaffold_frame)

        # Side-to-Side Group
        s2s_frame = QFrame()
        s2s_frame.setStyleSheet("background-color: #262626; border-radius: 6px; padding: 5px; margin-top: 5px;")
        s2s_layout = QVBoxLayout(s2s_frame)
        s2s_layout.addWidget(QLabel("<b>Side-to-Side (AD Tap)</b>"))
        s2s_layout.addWidget(UI_Toggle("Enable Side-to-Side", STATE, 's2s_enabled'))
        s2s_layout.addWidget(UI_Toggle("Only when clicking (Mouse Held)", STATE, 's2s_only_clicking'))
        s2s_layout.addWidget(UI_Slider("Hold Duration (ms):", 10, 500, STATE.s2s_duration,
                                       lambda v: setattr(STATE, 's2s_duration', v)))
        s2s_layout.addWidget(UI_Slider("Interval Between Taps (ms):", 50, 1000, STATE.s2s_interval,
                                       lambda v: setattr(STATE, 's2s_interval', v)))
        layout.addWidget(s2s_frame)

        layout.addStretch()

    def setup_utility_tab(self):
        layout = QVBoxLayout(self.utility_tab)
        layout.addWidget(UI_Toggle("Enable WS Tap (W-Tap)", STATE, 'ws_tap_enabled'))
        layout.addStretch()

    def setup_render_tab(self):
        layout = QVBoxLayout(self.render_tab)

        # Theme Settings Frame
        theme_frame = QFrame()
        theme_frame.setStyleSheet("background-color: #262626; border-radius: 6px; padding: 5px;")
        theme_layout = QVBoxLayout(theme_frame)
        theme_layout.addWidget(QLabel("<b>Theme Customization</b>"))

        theme_layout.addWidget(UI_Slider("Theme Red:", 0, 255, STATE.theme_color[0], self.update_theme_r))
        theme_layout.addWidget(UI_Slider("Theme Green:", 0, 255, STATE.theme_color[1], self.update_theme_g))
        theme_layout.addWidget(UI_Slider("Theme Blue:", 0, 255, STATE.theme_color[2], self.update_theme_b))

        theme_layout.addWidget(QLabel("<b>Dynamic Coloring</b>"))
        theme_layout.addWidget(UI_Toggle("Rainbow GUI", STATE, 'rainbow_gui', lambda x: SIGNALS.update_style.emit()))
        theme_layout.addWidget(UI_Toggle("Rainbow ArrayList", STATE, 'rainbow_arraylist'))
        theme_layout.addWidget(UI_Toggle("Monochrome Rainbow Mode", STATE, 'monochrome_rainbow'))

        theme_layout.addWidget(QLabel("<b>Overlay Settings</b>"))
        theme_layout.addWidget(UI_Toggle("ArrayList Text Shadow (Glow)", STATE, 'arraylist_glow'))

        layout.addWidget(theme_frame)
        layout.addStretch()

        destruct_btn = QPushButton("Destruct (Close polusx)")
        destruct_btn.setStyleSheet("background-color: #AA0000; padding: 10px; font-weight: bold; font-size: 14px;")
        destruct_btn.clicked.connect(self.exit_app)
        layout.addWidget(destruct_btn)

    def update_theme_r(self, val):
        STATE.theme_color[0] = val;
        SIGNALS.update_style.emit()

    def update_theme_g(self, val):
        STATE.theme_color[1] = val;
        SIGNALS.update_style.emit()

    def update_theme_b(self, val):
        STATE.theme_color[2] = val;
        SIGNALS.update_style.emit()

    def apply_dynamic_style(self):
        c = get_dynamic_color(is_gui=True)
        r, g, b = c.red(), c.green(), c.blue()
        hr, hg, hb = max(0, r - 30), max(0, g - 30), max(0, b - 30)

        hex_base = f"#{r:02x}{g:02x}{b:02x}"
        hex_hover = f"#{hr:02x}{hg:02x}{hb:02x}"

        # polus lowercase white, x lowercase blue/theme
        self.title_label.setText(f"<span style='color: white;'>polus</span><span style='color: {hex_base};'>x</span>")

        # Explicitly styling ALL default elements
        self.setStyleSheet(f"""
            QWidget {{ color: #EEE; font-family: Arial; font-size: 13px; background-color: #111; }}
            QFrame {{ background-color: transparent; }}
            QLabel {{ color: #EEE; background-color: transparent; }}

            QPushButton {{ background-color: {hex_base}; border: none; padding: 6px 12px; border-radius: 4px; font-weight: bold; color: #FFF; }}
            QPushButton:hover {{ background-color: {hex_hover}; }}

            QSpinBox, QLineEdit {{ background-color: #333; border: 1px solid #555; padding: 4px; border-radius: 4px; }}
            QSpinBox::up-button {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 16px;
                border-left: 1px solid #555;
                border-top-right-radius: 4px;
                background-color: #2A2A2A;
            }}
            QSpinBox::up-button:hover {{ background-color: {hex_base}; }}
            QSpinBox::up-arrow {{
                width: 0; height: 0;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-bottom: 4px solid #EEE;
            }}
            QSpinBox::down-button {{
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 16px;
                border-left: 1px solid #555;
                border-bottom-right-radius: 4px;
                background-color: #2A2A2A;
            }}
            QSpinBox::down-button:hover {{ background-color: {hex_base}; }}
            QSpinBox::down-arrow {{
                width: 0; height: 0;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 4px solid #EEE;
            }}

            QSlider::groove:horizontal {{ height: 6px; background: #333; border-radius: 3px; }}
            QSlider::handle:horizontal {{ background: {hex_base}; width: 14px; margin: -4px 0; border-radius: 7px; }}

            QTabWidget::pane {{ border: 1px solid #444; border-radius: 4px; background: #1C1C1C; }}
            QTabBar::tab {{ background: #2A2A2A; padding: 8px 15px; margin: 2px; border-top-left-radius: 4px; border-top-right-radius: 4px; }}
            QTabBar::tab:selected {{ background: {hex_base}; color: white; }}
            QTabBar::tab:hover:!selected {{ background: #333; }}

            QCheckBox {{ padding: 4px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; background-color: #333; border: 1px solid #555; border-radius: 4px; }}
            QCheckBox::indicator:checked {{ background-color: {hex_base}; border: 1px solid {hex_base}; image: none; }}

            QToolTip {{ background-color: #222; color: #FFF; border: 1px solid #555; font-family: Arial; }}
            QMenu {{ background-color: #1A1A1A; color: #EEE; border: 1px solid #444; font-family: Arial; }}
            QMenu::item:selected {{ background-color: {hex_base}; }}
            QScrollBar:vertical {{ background: #1A1A1A; width: 10px; margin: 0px; }}
            QScrollBar::handle:vertical {{ background: #444; border-radius: 5px; min-height: 20px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

    def toggle_visibility(self):
        STATE.gui_visible = not STATE.gui_visible
        if STATE.gui_visible:
            self.show()
            self.raise_()
            self.activateWindow()
        else:
            self.hide()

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
        STATE.clicking = False
        STATE.scaffold = False
        STATE.s2s_enabled = False
        self.array_list.hide()

        self.fade_animation.setStartValue(QRect(self.x(), self.y(), self.width(), self.height()))
        self.fade_animation.setEndValue(QRect(self.x(), self.y(), 0, 0))
        self.fade_animation.start()

        QTimer.singleShot(700, QApplication.quit)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = PolusXApp()
    window.show()
    sys.exit(app.exec())