#!/usr/bin/env python3
"""Qt user interface (KDE/Breeze) for the Mad Catz R.A.T. DWS.

Start:  python3 tools/ratdws_gui.py
        python3 tools/ratdws_gui.py --demo docs/profile1.bin    (look around without a mouse)
"""
import os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ratdws_core as core
import ratdws_backup as bk
import ratdws_library as lib
import ratdws_watch as watch
import atexit, json, shutil, signal, subprocess
import ratdws_log as rlog
from ratdws_log import log
from ratdws_i18n import T, LANG, saved, set_saved
from PyQt6.QtCore import (QThread, pyqtSignal, Qt, QTimer, QSettings, QEvent, QUrl, QT_VERSION_STR,
                          qInstallMessageHandler, QtMsgType)
from PyQt6.QtCore import PYQT_VERSION_STR
from PyQt6.QtGui import QIcon, QGuiApplication, QDesktopServices, QFontDatabase
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox,
    QSpinBox, QCheckBox, QLineEdit, QPushButton, QLabel, QMessageBox, QTabWidget, QListWidget,
    QTreeWidget, QTreeWidgetItem, QHeaderView, QStackedWidget, QDialog, QDialogButtonBox, QGroupBox, QSplitter, QRadioButton, QFileDialog, QSizePolicy, QGridLayout, QToolButton, QSystemTrayIcon, QMenu, QInputDialog, QPlainTextEdit,
    QFrame)


HERE = os.path.dirname(os.path.abspath(__file__))
REPO_URL = "https://github.com/Spider19996/RAT-DWS-Linux"


def icon(name):
    return QIcon.fromTheme(name)


class Worker(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except core.DeviceError as e:
            log.error("Gerätefehler: %s", e)
            self.failed.emit(str(e))
        except Exception as e:
            log.exception("Fehler in einer Hintergrundaufgabe")
            self.failed.emit(f"{type(e).__name__}: {e}")


def ask(parent, title, text):
    """Yes/No question with translated buttons. Returns StandardButton.Yes or .No."""
    box = QMessageBox(QMessageBox.Icon.Question, title, text, QMessageBox.StandardButton.NoButton, parent)
    yes = box.addButton(T("Ja"), QMessageBox.ButtonRole.YesRole)
    no = box.addButton(T("Nein"), QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(no)
    box.exec()
    return QMessageBox.StandardButton.Yes if box.clickedButton() is yes else QMessageBox.StandardButton.No


def hint(text):
    l = QLabel(text)
    l.setWordWrap(True)
    l.setEnabled(False)          # dimmed like hint texts in KDE settings
    return l


# ------------------------------------------------------------------ macro dialog
MODIFIER_NAMES = {224 + i: n for i, n in enumerate(
    ["ctrl", "shift", "alt", "gui", "rctrl", "rshift", "ralt", "rgui"])}
MACRO_DIR = lib.MACRO_DIR
# mouse buttons in the macro (HID button numbers of the mouse)
MOUSE_NAMES = {1: T("Linke Maustaste"), 2: T("Rechte Maustaste"), 3: T("Mittlere Maustaste (Rad)"),
               4: T("Maustaste Zurück"), 5: T("Maustaste Vor")}


def key_name(v):
    return core.display_key(core.KEY_NAME.get(v) or MODIFIER_NAMES.get(v, f"usage{v}"))


def step_text(s):
    k, v = s
    if k == "key_down":
        return T("Taste {k} drücken").format(k=key_name(v))
    if k == "key_up":
        return T("Taste {k} loslassen").format(k=key_name(v))
    if k == "mouse_down":
        return T("{name} drücken").format(name=MOUSE_NAMES.get(v, v))
    if k == "mouse_up":
        return T("{name} loslassen").format(name=MOUSE_NAMES.get(v, v))
    if k == "wheel":
        return T("Mausrad hoch") if v > 0 else T("Mausrad runter")
    if k == "consumer":
        return T("Medien: {n}").format(n=next((n for n, u in core.CONSUMER if u == v), f"0x{v:x}"))
    return T("Pause {v} ms").format(v=v)


def group_rows(steps):
    """Groups related steps for display (e.g. key down + key up
    = 'tap key a'). Returns [(start, end, text)]; the steps themselves stay unchanged."""
    rows, i, n = [], 0, len(steps)
    while i < n:
        j, mods = i, []
        while j < n and steps[j][0] == "key_down" and 224 <= steps[j][1] <= 231:
            mods.append(steps[j][1]); j += 1
        if j + 1 < n and steps[j][0] == "key_down" and not 224 <= steps[j][1] <= 231 \
                and steps[j + 1] == ("key_up", steps[j][1]):
            end = j + 2
            ups = [("key_up", m) for m in reversed(mods)]
            if steps[end:end + len(mods)] == ups:
                end += len(mods)
                combo = "+".join([key_name(m) for m in mods] + [key_name(steps[j][1])])
                rows.append((i, end, T("Taste {k} antippen").format(k=combo)))
                i = end
                continue
        if steps[i][0] == "mouse_down" and i + 1 < n and steps[i + 1] == ("mouse_up", steps[i][1]):
            rows.append((i, i + 2, T("Mausklick: {name}").format(name=MOUSE_NAMES.get(steps[i][1], steps[i][1]))))
            i += 2
            continue
        rows.append((i, i + 1, step_text(steps[i])))
        i += 1
    return rows


def _evdev_to_hid():
    t = {}
    for row, start in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
        for i, ch in enumerate(row):
            t[start + i] = 4 + ord(ch) - 97                      # a=4 ... z=29
    for i in range(10):
        t[2 + i] = 30 + i                                          # 1..9 = 30..38, 0 = 39
    t.update({28: 40, 1: 41, 14: 42, 15: 43, 57: 44, 12: 45, 13: 46, 26: 47, 27: 48, 43: 49, 39: 51,
              40: 52, 41: 53, 51: 54, 52: 55, 53: 56, 58: 57, 99: 70, 70: 71, 119: 72, 110: 73,
              102: 74, 104: 75, 111: 76, 107: 77, 109: 78, 106: 79, 105: 80, 108: 81, 103: 82,
              29: 224, 42: 225, 56: 226, 125: 227, 97: 228, 54: 229, 100: 230, 126: 231})
    for i in range(10):
        t[59 + i] = 58 + i                                         # F1..F10
    t[87], t[88] = 68, 69                                          # F11, F12
    for i in range(12):
        t[183 + i] = 104 + i                                       # F13..F24
    return t


EVDEV_TO_HID = _evdev_to_hid()


KEY_GROUPS = [
    (T("Funktionstasten"), [f"f{i}" for i in range(1, 25)], 6),
    (T("Navigation"), ["insert", "home", "pageup", "delete", "end", "pagedown", "up", "down", "left", "right"], 3),
    (T("Sondertasten"), ["esc", "tab", "enter", "space", "backspace", "capslock", "printscreen",
                         "scrolllock", "pause", "menu"], 4),
    (T("Ziffernblock"), ["numlock", "kpdiv", "kpmul", "kpminus", "kp7", "kp8", "kp9", "kpplus",
                         "kp4", "kp5", "kp6", "kpenter", "kp1", "kp2", "kp3", "kpdot", "kp0"], 4),
    (T("Buchstaben"), list("abcdefghijklmnopqrstuvwxyz"), 9),
    (T("Ziffern"), list("1234567890"), 10),
]


class KeyPicker(QDialog):
    """Chooses a key combination with buttons: modifiers can be toggled on and combined with one key,
    or taken alone (e.g. only Strg)."""

    def __init__(self, parent, mods=0):
        super().__init__(parent)
        self.setWindowTitle(T("Taste auswählen"))
        self.key, self.mods = None, mods
        lay = QVBoxLayout(self)

        box = QGroupBox(T("Zusatztasten (gehalten, auch allein möglich)"))
        grid = QGridLayout(box)
        self.mod_btns = {}
        for i, (name, bit) in enumerate((("ctrl", 1), ("shift", 2), ("alt", 4), ("gui", 8),
                                         ("rctrl", 16), ("rshift", 32), ("ralt", 64), ("rgui", 128))):
            b = QPushButton(core.display_key(name))
            b.setCheckable(True)
            b.setChecked(bool(mods & bit))
            b.toggled.connect(self._update)
            grid.addWidget(b, i // 4, i % 4)
            self.mod_btns[bit] = b
        lay.addWidget(box)

        tabs = QTabWidget()
        self.key_btns = []
        for title, names, cols in KEY_GROUPS:
            page = QWidget()
            g = QGridLayout(page)
            for i, name in enumerate(names):
                b = QPushButton(core.display_key(name))
                b.setCheckable(True)
                b.setMinimumWidth(64)
                b.clicked.connect(lambda checked, n=name, btn=b: self._key(n, btn, checked))
                g.addWidget(b, i // cols, i % cols)
                self.key_btns.append(b)
            g.setRowStretch(g.rowCount(), 1)
            tabs.addTab(page, title)
        lay.addWidget(tabs, 1)

        self.preview = QLabel()
        lay.addWidget(self.preview)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        lay.addWidget(bb)
        self._update()

    def _key(self, name, btn, checked):
        for b in self.key_btns:
            if b is not btn:
                b.setChecked(False)
        self.key = core.KEYS[name] if checked else None
        self._update()

    def _update(self):
        self.mods = sum(bit for bit, b in self.mod_btns.items() if b.isChecked())
        keys = [self.key] if self.key is not None else []
        if self.mods or keys:
            self.preview.setText(T("Auswahl: {k}").format(k=core.keys_display(self.mods, keys)))
        else:
            self.preview.setText(T("Noch nichts ausgewählt."))
        self.ok.setEnabled(bool(self.mods or keys))


class KeyInput(QWidget):
    """Field in which you simply press the keys (like KDE shortcuts). With the "Aa" button
    the combination can alternatively be typed as text (e.g. for Alt+Tab, which KDE itself intercepts)."""
    changed = pyqtSignal()

    def __init__(self, single=False):
        super().__init__()
        self.single = single
        self.mods, self.keys = 0, []
        self.held, self.chord_mods, self.chord_keys = set(), 0, []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.installEventFilter(self)
        self.toggle = QToolButton()
        self.toggle.setText("Aa")
        self.toggle.setCheckable(True)
        self.toggle.setToolTip(T("Als Text eingeben, z. B. Strg+A (für Tasten, die KDE selbst abfängt)"))
        self.special = QToolButton()
        self.special.setIcon(icon("input-keyboard"))
        self.special.setToolTip(T("Taste aus einer Liste wählen (auch F13 bis F24 und andere Tasten, die es auf vielen Tastaturen nicht gibt)"))
        self.special.clicked.connect(self._pick)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.special)
        lay.addWidget(self.toggle)
        self.toggle.toggled.connect(self._mode)
        self.edit.textEdited.connect(lambda _t: self.changed.emit() if self.toggle.isChecked() else None)
        self._mode(False)

    def _mode(self, text_mode):
        if text_mode:
            self.edit.setReadOnly(False)
            self.edit.setPlaceholderText(T("z. B. Strg+A"))
            self.edit.setText(core.keys_to_text(self.mods, self.keys) if (self.mods or self.keys) else "")
        else:
            txt = self.edit.text().strip()
            if self.toggle.hasFocus() or txt:
                try:
                    if txt:
                        m, k = core.text_to_keys(txt)
                        self.mods, self.keys = m, k
                except ValueError:
                    pass
            self.edit.setReadOnly(True)
            self.edit.setPlaceholderText(T("Hier die Tasten drücken …"))
            self._show()
        self.changed.emit()

    def _pick(self):
        dlg = KeyPicker(self, self.mods)
        if dlg.exec():
            keys = [dlg.key] if dlg.key is not None else []
            if self.single:                    # only one key allowed: modifier alone counts as that key
                keys = keys or [224 + dlg.mods.bit_length() - 1]
                self.set_value(0, keys)
            else:
                self.set_value(dlg.mods, keys)
            self.changed.emit()

    def _show(self):
        self.edit.setText(core.keys_display(self.mods, self.keys) if (self.mods or self.keys) else "")

    def set_value(self, mods, keys):
        self.mods, self.keys = mods, list(keys)
        if self.toggle.isChecked():
            self.edit.setText(core.keys_to_text(mods, keys) if (mods or keys) else "")
        else:
            self._show()

    def clear(self):
        self.set_value(0, [])

    def value(self):
        """(modifier, [keys]); raises ValueError if nothing or something unusable was entered."""
        if self.toggle.isChecked():
            return core.text_to_keys(self.edit.text())
        if not (self.mods or self.keys):
            raise ValueError(T("Keine Taste angegeben."))
        return self.mods, list(self.keys)

    def eventFilter(self, obj, ev):
        if obj is not self.edit or self.toggle.isChecked():
            return False
        t = ev.type()
        if t == QEvent.Type.ShortcutOverride:                          # Ctrl+A etc. are not program shortcuts
            ev.accept()
            return True
        if t == QEvent.Type.FocusOut:
            self.held.clear()
            return False
        if t not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return False
        if ev.isAutoRepeat():
            return True
        u = EVDEV_TO_HID.get(ev.nativeScanCode() - 8)
        if u is None:
            return True
        if t == QEvent.Type.KeyPress:
            if not self.held:                                          # a new combination begins
                self.chord_mods, self.chord_keys = 0, []
            self.held.add(u)
            if self.single:                                            # only one key: the last one pressed counts
                self.chord_mods, self.chord_keys = 0, []
            if 224 <= u <= 231:
                self.chord_mods |= 1 << (u - 224)
            elif u not in self.chord_keys and len(self.chord_keys) < (1 if self.single else 3):
                self.chord_keys.append(u)
            self.mods, self.keys = self.chord_mods, list(self.chord_keys)
            self._show()
            self.changed.emit()
        else:
            self.held.discard(u)
        return True


# choice when adding: (display, internal kind)
STEP_KINDS = [(T("Taste antippen"), "tap"), (T("Text eintippen"), "text"), (T("Mausklick"), "click"),
              (T("Pause"), "delay"), (T("Mausrad"), "wheel"), (T("Medientaste"), "consumer"),
              (T("Taste drücken und halten"), "key_down"), (T("Taste loslassen"), "key_up"),
              (T("Maustaste drücken und halten"), "mouse_down"), (T("Maustaste loslassen"), "mouse_up")]


class StepList(QWidget):
    """List of macro steps with a row for adding."""
    changed = pyqtSignal()
    recording = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.steps = []
        self.rows = []
        self.rec_last = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setMinimumHeight(120)
        lay.addWidget(self.list)

        add = QHBoxLayout()
        self.kind = QComboBox()
        for n, k in STEP_KINDS:
            self.kind.addItem(n, k)
        self.kind.currentIndexChanged.connect(self._kind)
        self.text = QLineEdit()
        self.keyin = KeyInput()
        chars22 = self.fontMetrics().averageCharWidth() * 22      # width from the font, not in fixed pixels
        self.text.setMinimumWidth(chars22)
        self.keyin.edit.setMinimumWidth(chars22)
        self.num = QSpinBox()
        self.char_delay = QSpinBox()
        self.char_delay.setRange(0, 500)
        self.char_delay.setValue(15)
        self.char_delay.setSuffix(" ms")
        self.char_delay.setToolTip(T("Pause zwischen den Zeichen"))
        self.combo = QComboBox()
        self.add_btn = QPushButton(icon("list-add"), T("Hinzufügen"))
        self.add_btn.clicked.connect(self.add)
        self.text.returnPressed.connect(self.add)
        for w in (self.kind, self.keyin, self.text, self.num, self.char_delay, self.combo, self.add_btn):
            add.addWidget(w)
        add.setStretch(1, 1)
        add.setStretch(2, 1)
        lay.addLayout(add)

        rec = QHBoxLayout()
        self.rec_btn = QPushButton(icon("media-record"), T("Aufnehmen"))
        self.rec_btn.setCheckable(True)
        self.rec_btn.setToolTip(T("Tasten, die du jetzt drückst, werden als Schritte aufgenommen"))
        self.rec_btn.toggled.connect(self.toggle_record)
        self.rec_pauses = QCheckBox(T("Pausen mit aufnehmen"))
        self.rec_pauses.setToolTip(T("Auch die Zeit zwischen den Tastendrücken speichern"))
        rec.addWidget(self.rec_btn)
        rec.addWidget(self.rec_pauses)
        rec.addStretch()
        lay.addLayout(rec)
        self.rec_hint = hint(T("Aufnahme läuft: Drücke jetzt deine Tasten. Zum Beenden auf „Stopp“ klicken."))
        self.rec_hint.setVisible(False)
        lay.addWidget(self.rec_hint)

        act = QHBoxLayout()
        for label, ic, fn in ((T("Entfernen"), "list-remove", self.remove),
                              (T("Hoch"), "go-up", lambda: self.move(-1)),
                              (T("Runter"), "go-down", lambda: self.move(1)),
                              (T("Alle löschen"), "edit-clear", self.clear)):
            b = QPushButton(icon(ic), label)
            b.clicked.connect(fn)
            act.addWidget(b)
        act.addStretch()
        lay.addLayout(act)
        self._kind()

    def _kind(self):
        k = self.kind.currentData()
        self.keyin.setVisible(k in ("tap", "key_down", "key_up"))
        self.text.setVisible(k == "text")
        self.text.setPlaceholderText(T("Text zum Tippen"))
        self.num.setVisible(k == "delay")
        self.num.setRange(1, 60000); self.num.setValue(100); self.num.setSuffix(" ms")
        self.char_delay.setVisible(k == "text")
        self.combo.clear()
        self.combo.setVisible(k in ("wheel", "consumer", "click", "mouse_down", "mouse_up"))
        if k in ("click", "mouse_down", "mouse_up"):
            for n, name in MOUSE_NAMES.items():
                self.combo.addItem(name, n)
        elif k == "wheel":
            self.combo.addItem(T("hoch"), 1); self.combo.addItem(T("runter"), -1)
        elif k == "consumer":
            for n, u in core.CONSUMER:
                self.combo.addItem(n, u)

    def set_steps(self, steps):
        self.steps = list(steps)
        self.refresh()

    def refresh(self):
        self.rows = group_rows(self.steps)
        self.list.clear()
        for _s, _e, text in self.rows:
            self.list.addItem(text)
        self.changed.emit()

    def add(self):
        k = self.kind.currentData()
        try:
            if k == "tap":
                mods, keys = self.keyin.value()
                mod_codes = [224 + b for b in range(8) if mods >> b & 1]
                new = [("key_down", m) for m in mod_codes] + [("key_down", u) for u in keys] \
                    + [("key_up", u) for u in reversed(keys)] + [("key_up", m) for m in reversed(mod_codes)]
            elif k == "text":
                new = core.macro_from_text(self.text.text(), self.char_delay.value()).press
            elif k in ("key_down", "key_up"):
                mods, keys = self.keyin.value()
                codes = [224 + b for b in range(8) if mods >> b & 1] + keys
                new = [("key_down", u) for u in codes] if k == "key_down" \
                    else [("key_up", u) for u in reversed(codes)]       # release: reverse order
            elif k == "click":
                new = [("mouse_down", self.combo.currentData()), ("mouse_up", self.combo.currentData())]
            elif k in ("mouse_down", "mouse_up"):
                new = [(k, self.combo.currentData())]
            elif k == "delay":
                new = [(k, self.num.value())]
            else:
                new = [(k, self.combo.currentData())]
        except ValueError as e:
            QMessageBox.warning(self, T("Eingabe prüfen"), str(e))
            return
        row = self.list.currentRow()
        pos = self.rows[row][1] if 0 <= row < len(self.rows) else len(self.steps)   # after the selection
        self.steps[pos:pos] = new
        self.refresh()
        self.text.clear()
        self.keyin.clear()

    def remove(self):
        r = self.list.currentRow()
        if r >= 0:
            s, e, _ = self.rows[r]
            del self.steps[s:e]
            self.refresh()

    def move(self, d):
        r = self.list.currentRow()
        if r < 0 or not 0 <= r + d < len(self.rows):
            return
        a, b = sorted((r, r + d))
        (s1, e1, _), (s2, e2, _) = self.rows[a], self.rows[b]
        self.steps[s1:e2] = self.steps[s2:e2] + self.steps[s1:e1]
        self.refresh()
        self.list.setCurrentRow(r + d)

    # ---- recording
    def toggle_record(self, on):
        app = QApplication.instance()
        if on:
            self.rec_last = None
            app.installEventFilter(self)
            self.rec_btn.setText(T("Stopp"))
            self.rec_btn.setIcon(icon("media-playback-stop"))
        else:
            app.removeEventFilter(self)
            self.rec_btn.setText(T("Aufnehmen"))
            self.rec_btn.setIcon(icon("media-record"))
        self.rec_hint.setVisible(on)
        self.recording.emit(on)

    def stop_recording(self):
        if self.rec_btn.isChecked():
            self.rec_btn.setChecked(False)

    def hideEvent(self, ev):
        self.stop_recording()
        super().hideEvent(ev)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return False
        if ev.isAutoRepeat():
            return True
        usage = EVDEV_TO_HID.get(ev.nativeScanCode() - 8)          # scancode = evdev + 8 (X11 and Wayland)
        if usage is not None:
            now = time.monotonic()
            if self.rec_pauses.isChecked() and self.rec_last is not None:
                ms = int((now - self.rec_last) * 1000)
                if ms >= 15:
                    self.steps.append(("delay", min(ms, 60000)))
            self.rec_last = now
            self.steps.append(("key_down" if t == QEvent.Type.KeyPress else "key_up", usage))
            self.refresh()
            self.list.scrollToBottom()
        return True                                                   # do not pass keys on to the window

    def clear(self):
        if self.steps and ask(self, T("Alle löschen"), T("Alle Schritte dieser Liste löschen?")) \
                == QMessageBox.StandardButton.Yes:
            self.steps = []
            self.refresh()


class MacroDialog(QDialog):
    def __init__(self, macro, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Makro bearbeiten"))
        lay = QVBoxLayout(self)

        top = QFormLayout()
        self.name = QLineEdit(macro.name)
        self.name.setMaxLength(21)
        top.addRow(T("Name:"), self.name)
        lay.addLayout(top)

        self.once = QRadioButton(T("Einmal abspielen, wenn ich die Taste drücke"))
        self.repeat = QRadioButton(T("Wiederholen, solange ich die Taste gedrückt halte"))
        (self.repeat if macro.repeat_while_held else self.once).setChecked(True)
        lay.addWidget(self.once)
        lay.addWidget(self.repeat)

        box = QGroupBox(T("Ablauf"))
        bl = QVBoxLayout(box)
        bl.addWidget(hint(T("Diese Schritte laufen ab, sobald du die Taste drückst, von oben nach unten.")))
        self.press = StepList()
        self.press.set_steps(macro.press)
        bl.addWidget(self.press)
        lay.addWidget(box)

        self.adv = QGroupBox(T("Erweitert: zusätzlich beim Loslassen"))
        self.adv.setCheckable(True)
        self.adv.setChecked(bool(macro.release))
        al = QVBoxLayout(self.adv)
        al.addWidget(hint(T("Diese Schritte laufen ab, sobald du die Maustaste wieder loslässt. Beispiel: Beim Drücken wird "
                            "die Taste W gedrückt und gehalten, beim Loslassen wird W losgelassen. So bleibt W "
                            "genau so lange gedrückt, wie du die Maustaste hältst. Meist braucht man das nicht.")))
        self.release = StepList()
        self.release.set_steps(macro.release)
        al.addWidget(self.release)
        self.press.recording.connect(lambda on: self.release.stop_recording() if on else None)
        self.release.recording.connect(lambda on: self.press.stop_recording() if on else None)
        self.adv.toggled.connect(self.release.setVisible)
        self.release.setVisible(self.adv.isChecked())
        lay.addWidget(self.adv)

        self.size_lbl = QLabel()
        for w in (self.press, self.release):
            w.changed.connect(self.update_size)
        self.name.textChanged.connect(self.update_size)
        self.adv.toggled.connect(self.update_size)
        self.repeat.toggled.connect(self.update_size)

        bottom = QHBoxLayout()
        save = QPushButton(icon("document-save-as"), T("In Bibliothek speichern"))
        save.clicked.connect(self.save_lib)
        load = QPushButton(icon("document-open"), T("Aus Bibliothek laden …"))
        load.clicked.connect(self.load_lib)
        bottom.addWidget(save)
        bottom.addWidget(load)
        bottom.addStretch()
        bottom.addWidget(self.size_lbl)
        lay.addLayout(bottom)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Abbrechen"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.update_size()
        hint_size = self.sizeHint()
        self.setFixedSize(hint_size)

    def update_size(self, *_):
        try:
            n = len(core.encode_macro(self.result_macro()))
            self.size_lbl.setText(T("Belegt {n} Byte auf der Maus").format(n=n))
        except ValueError as e:
            self.size_lbl.setText(str(e))

    def result_macro(self):
        return core.Macro(self.name.text().strip(), list(self.press.steps),
                          list(self.release.steps) if self.adv.isChecked() else [],
                          self.repeat.isChecked())

    def set_macro(self, m):
        self.name.setText(m.name)
        (self.repeat if m.repeat_while_held else self.once).setChecked(True)
        self.press.set_steps(m.press)
        self.release.set_steps(m.release)
        self.adv.setChecked(bool(m.release))

    def save_lib(self):
        """Saves the macro in the library ("Makros" tab)."""
        m = self.result_macro()
        m.name = m.name or T("Neues Makro")
        path = lib.path_for(m.name)
        if os.path.exists(path) and ask(self, T("In Bibliothek speichern"),
                                        T("Ein Makro namens „{name}“ gibt es schon. Überschreiben?")
                                        .format(name=m.name)) != QMessageBox.StandardButton.Yes:
            return
        lib.save(m, path)
        QMessageBox.information(self, T("In Bibliothek speichern"),
                                T("Gespeichert als „{name}“. Du findest es im Reiter „Makros“.").format(name=m.name))

    def load_lib(self):
        pick = LibraryPicker(self)
        if pick.exec() and pick.macro() is not None:
            self.set_macro(pick.macro())


class LibraryPicker(QDialog):
    """Choice of a saved macro from the library."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Makro aus Bibliothek wählen"))
        self.setMinimumSize(480, 340)
        lay = QVBoxLayout(self)
        self.items = lib.entries()
        if not self.items:
            lay.addWidget(hint(T("Die Bibliothek ist noch leer.")))
        self.list = QListWidget()
        for path, m in self.items:
            self.list.addItem(T("{name} – {n} Schritte, {b} Byte").format(
                name=m.name or os.path.basename(path), n=len(m.press) + len(m.release), b=lib.size(m)))
        if self.items:
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Abbrechen"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def macro(self):
        r = self.list.currentRow()
        return self.items[r][1] if r >= 0 else None


class MacroLibraryTab(QWidget):
    """"Makros" tab: manage saved macros (new, edit, copy, rename, delete,
    import, export) and put them on a button of the current profile."""
    assign = pyqtSignal(object)                                       # Macro

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.addWidget(hint(T("Hier liegen deine gespeicherten Makros. Sie gehören zu keinem Profil: "
                               "Mit „Auf Taste legen“ kopierst du eines auf eine Taste des aktuellen Profils.")))
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([T("Name"), T("Schritte"), T("Größe")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(self.fontMetrics().height() * 6)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.currentItemChanged.connect(self.on_select)
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit())
        self.tree.setMinimumWidth(self.fontMetrics().averageCharWidth() * 34)
        body = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(self.tree, 1)
        body.addLayout(left, 1)
        self.empty = hint(T("Noch keine Makros gespeichert. Lege mit „Neu“ eines an oder speichere eines "
                            "im Makro-Editor mit „In Bibliothek speichern“."))
        left.addWidget(self.empty)

        right = QVBoxLayout()
        body.addLayout(right, 1)
        outer.addLayout(body, 1)

        # preview: what the selected macro does (steps from top to bottom)
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: bold;")
        self.mode = QLabel()
        self.mode.setEnabled(False)
        self.mode.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right.addWidget(self.title)
        right.addWidget(self.mode)
        self.preview = QListWidget()
        self.preview.setMinimumWidth(self.fontMetrics().averageCharWidth() * 30)
        right.addWidget(self.preview, 1)

        self.use = QPushButton(icon("go-next"), T("Auf Taste legen …"))
        self.use.setDefault(True)
        self.use.clicked.connect(self.to_button)
        self.buttons = {}
        right.addWidget(self.use)
        grid = QGridLayout()
        for i, (key, ic, label, fn) in enumerate((
                ("new", "document-new", T("Neu"), self.new),
                ("edit", "document-edit", T("Bearbeiten"), self.edit),
                ("dup", "edit-copy", T("Duplizieren"), self.duplicate),
                ("rename", "edit-rename", T("Umbenennen"), self.rename),
                ("delete", "edit-delete", T("Löschen"), self.delete),
                ("import", "document-import", T("Importieren …"), self.import_files),
                ("export", "document-export", T("Exportieren …"), self.export_file),
                ("folder", "folder-open", T("Ordner öffnen"), self.open_folder))):
            b = QPushButton(icon(ic), label)
            b.clicked.connect(fn)
            self.buttons[key] = b
            grid.addWidget(b, i // 2, i % 2)
        right.addLayout(grid)
        self.refresh()

    # ---- list
    def cur_path(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def refresh(self, select=None):
        keep = select or self.cur_path()
        self.items = lib.entries()
        self.tree.clear()
        for path, m in self.items:
            it = QTreeWidgetItem([m.name or os.path.basename(path), str(len(m.press) + len(m.release)),
                                  T("{b} Byte").format(b=lib.size(m))])
            it.setData(0, Qt.ItemDataRole.UserRole, path)
            self.tree.addTopLevelItem(it)
            if path == keep:
                self.tree.setCurrentItem(it)
        if self.tree.currentItem() is None and self.items:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.empty.setVisible(not self.items)
        self.on_select()

    def on_select(self, *_):
        path = self.cur_path()
        for key in ("edit", "dup", "rename", "delete", "export"):
            self.buttons[key].setEnabled(path is not None)
        self.use.setEnabled(path is not None)
        self.preview.clear()
        if path is None:
            self.title.setText("")
            self.mode.setText("")
            return
        try:
            m = lib.load(path)
        except (OSError, ValueError, TypeError, KeyError):
            return
        self.title.setText(m.name or os.path.basename(path))
        self.mode.setText(T("Wiederholt, solange die Taste gehalten wird") if m.repeat_while_held
                          else T("Läuft einmal beim Drücken der Taste"))
        for _s, _e, text in group_rows(m.press):
            self.preview.addItem(text)
        if m.release:
            self.preview.addItem(T("— beim Loslassen —"))
            for _s, _e, text in group_rows(m.release):
                self.preview.addItem(text)

    # ---- actions
    def new(self):
        dlg = MacroDialog(core.Macro(), self)
        if dlg.exec():
            m = dlg.result_macro()
            m.name = m.name or T("Neues Makro")
            self.refresh(lib.save(m))

    def edit(self):
        path = self.cur_path()
        if path is None:
            return
        old = lib.load(path)
        dlg = MacroDialog(old, self)
        if dlg.exec():
            m = dlg.result_macro()
            m.name = m.name or T("Neues Makro")
            if m.name == old.name:
                lib.save(m, path)
                self.refresh(path)
            else:                                                     # name changed: rename the file too
                new = lib.unique_path(m.name, ignore=path)
                lib.save(m, new)
                if new != path:
                    lib.delete(path)
                self.refresh(new)

    def duplicate(self):
        path = self.cur_path()
        if path:
            self.refresh(lib.duplicate(path))

    def rename(self):
        path = self.cur_path()
        if not path:
            return
        old = lib.load(path)
        text, ok = QInputDialog.getText(self, T("Umbenennen"), T("Neuer Name (höchstens 21 Zeichen):"),
                                        text=old.name)
        if ok and text.strip():
            self.refresh(lib.rename(path, text))

    def delete(self):
        path = self.cur_path()
        if path and ask(self, T("Löschen"), T("Makro „{name}“ endgültig aus der Bibliothek löschen?\n"
                                              "Auf der Maus gespeicherte Kopien bleiben unverändert.")
                        .format(name=lib.load(path).name or os.path.basename(path))) == QMessageBox.StandardButton.Yes:
            lib.delete(path)
            self.refresh()

    def import_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, T("Makros importieren"), os.path.expanduser("~"),
                                                T("Makro (*.json)"))
        errors, last = [], None
        for p in paths:
            try:
                last = lib.import_file(p)
            except (OSError, ValueError, TypeError, KeyError) as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        if errors:
            QMessageBox.warning(self, T("Fehler"), "\n".join(errors))
        if paths:
            self.refresh(last)

    def export_file(self):
        path = self.cur_path()
        if not path:
            return
        default = os.path.join(os.path.expanduser("~"), os.path.basename(path))
        dest, _ = QFileDialog.getSaveFileName(self, T("Makro exportieren"), default, T("Makro (*.json)"))
        if dest:
            if not dest.endswith(".json"):
                dest += ".json"
            try:
                lib.export_file(path, dest)
            except OSError as e:
                QMessageBox.warning(self, T("Fehler"), str(e))

    def open_folder(self):
        os.makedirs(lib.MACRO_DIR, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(lib.MACRO_DIR))

    def to_button(self):
        path = self.cur_path()
        if path:
            self.assign.emit(lib.load(path))


# ------------------------------------------------------------------ button mapping
class FuncEditor(QWidget):
    """Chooses the function of a button and shows only the matching fields."""
    changed = pyqtSignal()
    edit_macro = pyqtSignal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox()
        last = None
        for key, code, label, group in core.FUNCTIONS:
            if group != last:
                self.combo.addItem(f"— {group} —", None)
                it = self.combo.model().item(self.combo.count() - 1)
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                last = group
            self.combo.addItem(label, key)
        self.combo.addItem(T("Unbekannt (unverändert)"), "raw")
        lay.addWidget(QLabel(T("Funktion:")))
        lay.addWidget(self.combo)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        lay.addStretch()

        def page(*widgets, note=None):
            w = QWidget()
            f = QFormLayout(w)
            f.setContentsMargins(0, 8, 0, 0)
            for label, wd in widgets:
                f.addRow(label, wd)
            if note:
                f.addRow(hint(note))
            self.stack.addWidget(w)
            return self.stack.count() - 1

        self.mouse_btn = QComboBox()
        for n, v in core.MOUSE_BTNS:
            self.mouse_btn.addItem(n, v)
        self.wheel_dir = QComboBox()
        for i, n in enumerate(core.WHEEL_DIRS):
            self.wheel_dir.addItem(n, i)
        self.keys = KeyInput()
        self.media = QComboBox()
        for n, u in core.CONSUMER:
            self.media.addItem(n, u)
        self.px, self.py = QSpinBox(), QSpinBox()
        for s in (self.px, self.py):
            s.setRange(100, 16000); s.setSingleStep(100); s.setSuffix(" DPI"); s.setValue(400)
        self.macro_btn = QPushButton(icon("document-edit"), T("Makro bearbeiten …"))
        self.macro_info = QLabel()

        self.pages = {"none": page(note=T("Diese Funktion hat keine Einstellungen.")),
                      "mouse": page((T("Maustaste:"), self.mouse_btn)),
                      "wheel": page((T("Richtung:"), self.wheel_dir),
                                    note=T("Belegt die Rad-Richtung. Damit lässt sich z. B. Rad hoch/runter vertauschen.")),
                      "keys": page((T("Tasten:"), self.keys),
                                   note=T("Klick ins Feld und drück die Tasten, die die Maus senden soll (bis zu 3 plus Strg, Umschalt, Alt, Win).")),
                      "consumer": page((T("Medientaste:"), self.media)),
                      "precision": page(("X:", self.px), ("Y:", self.py),
                                        note=T("Solange die Taste gehalten wird, wechselt die Maus auf diese DPI.")),
                      "macro": page(("", self.macro_btn), ("", self.macro_info))}
        self.combo.currentIndexChanged.connect(self._func)
        for w in (self.mouse_btn, self.wheel_dir, self.media):
            w.currentIndexChanged.connect(self.changed)
        for w in (self.px, self.py):
            w.valueChanged.connect(self.changed)
        self.keys.changed.connect(self.changed)
        self.macro_btn.clicked.connect(self.edit_macro)
        self.raw = bytes(6)
        self._loading = False

    def _func(self):
        k = self.combo.currentData()
        page = {"mouse": "mouse", "wheel": "wheel", "keys": "keys", "consumer": "consumer",
                "precision": "precision", "macro": "macro"}.get(k, "none")
        self.stack.setCurrentIndex(self.pages[page])
        if not self._loading:
            self.changed.emit()

    def load(self, entry):
        self._loading = True
        self.raw = bytes(entry)
        k, p = core.decode_button(entry)
        self.combo.setCurrentIndex(self.combo.findData(k))
        if k == "mouse":
            self.mouse_btn.setCurrentIndex(max(0, self.mouse_btn.findData(p["button"])))
        elif k == "wheel":
            self.wheel_dir.setCurrentIndex(min(p["dir"], 3))
        elif k == "keys":
            self.keys.set_value(p["mods"], p["usages"])
        elif k == "consumer":
            i = self.media.findData(p["usage"])
            if i < 0:
                self.media.addItem(f"0x{p['usage']:04x}", p["usage"]); i = self.media.count() - 1
            self.media.setCurrentIndex(i)
        elif k == "precision":
            self.px.setValue(p["x"]); self.py.setValue(p["y"])
        self._loading = False
        self._func()

    def value(self):
        """Current entry (6 bytes). Raises ValueError for invalid input."""
        k = self.combo.currentData()
        if k == "raw":
            return self.raw
        if k == "mouse":
            return core.encode_button(k, {"button": self.mouse_btn.currentData()})
        if k == "wheel":
            return core.encode_button(k, {"dir": self.wheel_dir.currentData()})
        if k == "keys":
            mods, keys = self.keys.value()
            return core.encode_button(k, {"mods": mods, "usages": keys})
        if k == "consumer":
            return core.encode_button(k, {"usage": self.media.currentData()})
        if k == "precision":
            return core.encode_button(k, {"x": self.px.value(), "y": self.py.value()})
        return core.encode_button(k)


# ------------------------------------------------------------------ main window
# buttons grouped by position/purpose (numbers = position in the profile, see core.BUTTONS)
BUTTON_GROUPS = [(T("Maustasten"), [0, 1, 2]),
                 (T("Seitentasten"), [3, 4]),
                 (T("Zusatztasten"), [5, 6, 7]),
                 (T("Mausrad"), [10, 11, 9, 8]),
                 (T("Daumenrad"), [12, 13])]


DISCLAIMER = ("Haftungsausschluss: Dieses Programm schreibt direkt in die Maus. Falsche oder "
              "unterbrochene Schreibvorgänge können die Maus unbrauchbar machen. Benutzung auf "
              "eigene Gefahr, ohne jede Gewähr.")


def disclaimer_accepted():
    return QSettings("ratdws", "ratdws").value("disclaimer_accepted", False, type=bool)


def ask_disclaimer():
    """Notice window on the very first start. True if the user confirms it (remembered)."""
    if disclaimer_accepted():
        return True
    dlg = QDialog()
    dlg.setWindowTitle("R.A.T. DWS")
    svg = os.path.join(HERE, "..", "packaging", "ratdws.svg")
    dlg.setWindowIcon(QIcon.fromTheme("ratdws", QIcon(svg)))
    outer = QVBoxLayout(dlg)
    outer.setContentsMargins(24, 20, 24, 16)
    outer.setSpacing(12)

    head = QHBoxLayout()
    head.setSpacing(16)
    pic = QLabel()
    pic.setPixmap(QIcon.fromTheme("dialog-warning").pixmap(48, 48))
    pic.setAlignment(Qt.AlignmentFlag.AlignTop)
    head.addWidget(pic)
    col = QVBoxLayout()
    title = QLabel("<b>" + T("Wichtiger Hinweis") + "</b>")
    f = title.font()
    f.setPointSizeF(f.pointSizeF() * 1.5)
    title.setFont(f)
    col.addWidget(title)
    sub = QLabel(T("Bitte vor der ersten Benutzung lesen"))
    sub.setEnabled(False)                                        # dimmed like a subtitle
    col.addWidget(sub)
    head.addLayout(col, 1)
    outer.addLayout(head)

    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFrameShadow(QFrame.Shadow.Sunken)
    outer.addWidget(line)

    width = dlg.fontMetrics().averageCharWidth() * 62
    body = QLabel(T(DISCLAIMER).split(": ", 1)[-1])              # text without the word "Haftungsausschluss:"
    body.setWordWrap(True)
    body.setMinimumWidth(width)
    outer.addWidget(body)
    lic = QLabel(T("Lizenz: GNU General Public License Version 3 (GPL-3.0-or-later). Freie Software, "
                   "ohne Gewähr. Den Lizenztext findest du in der Datei LICENSE."))
    lic.setWordWrap(True)
    lic.setEnabled(False)
    outer.addWidget(lic)

    buttons = QHBoxLayout()
    buttons.addStretch()
    quit_btn = QPushButton(T("Beenden"))
    ok_btn = QPushButton(T("Verstanden, auf eigene Gefahr"))
    ok_btn.setDefault(True)
    quit_btn.clicked.connect(dlg.reject)
    ok_btn.clicked.connect(dlg.accept)
    buttons.addWidget(quit_btn)
    buttons.addWidget(ok_btn)
    outer.addSpacing(6)
    outer.addLayout(buttons)
    dlg.setFixedSize(dlg.sizeHint())
    if dlg.exec():
        QSettings("ratdws", "ratdws").setValue("disclaimer_accepted", True)
        return True
    return False


_note_ids = {}                                           # last message shown per kind: (id, time)


def send_notification(title, body, ms=None, kind=None):
    """Desktop notification via notify-send. A new message of the same kind replaces the old one.
    False if not possible."""
    exe = shutil.which("notify-send")
    if not exe:
        return False
    args = [exe, "-p", "-a", "R.A.T. DWS", "-i", "ratdws"]
    if ms:                                               # otherwise: the display time set in the desktop (KDE)
        args += ["-t", str(ms)]
    now = time.monotonic()
    if kind in _note_ids and now - _note_ids[kind][1] < (ms or 10000) / 1000:   # only replace a message still on screen
        args += ["-r", str(_note_ids[kind][0])]
    try:
        res = subprocess.run(args + [title, body], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("notify-send fehlgeschlagen: %s", e)
        return False
    out = res.stdout.strip()
    if res.returncode != 0:
        log.warning("notify-send Fehlercode %s: %s", res.returncode, res.stderr.strip())
        return False
    if kind and out.isdigit():
        _note_ids[kind] = (int(out), now)
    return True


AUTOSTART_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                              "autostart", "ratdws.desktop")


def set_autostart(on):
    """Creates or removes the XDG autostart entry (starts the program with --minimized)."""
    try:
        if not on:
            if os.path.exists(AUTOSTART_FILE):
                os.remove(AUTOSTART_FILE)
            return
        os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
        script = os.path.abspath(__file__)
        with open(AUTOSTART_FILE, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=R.A.T. DWS\nIcon=ratdws\nTerminal=false\n"
                    f'Exec=python3 -B "{script}" --minimized\nX-GNOME-Autostart-enabled=true\n')
        log.info("Autostart eingerichtet: %s", AUTOSTART_FILE)
    except OSError as e:
        log.warning("Autostart nicht möglich: %s", e)


def match_rule(rules, window_class):
    """Profile for a window: first rule whose text occurs in the window class (case-insensitive)."""
    wc = (window_class or "").lower()
    for pattern, slot in rules:
        if pattern and pattern.lower() in wc:
            return slot
    return None


class RuleDialog(QDialog):
    """Create or change a "program -> profile" rule."""

    def __init__(self, parent, last_program, names, pattern="", slot=1):
        super().__init__(parent)
        self.setWindowTitle(T("Regel für ein Programm"))
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.pattern = QLineEdit(pattern)
        self.pattern.setPlaceholderText(T("Fensterklasse, z. B. firefox"))
        f.addRow(T("Programm:"), self.pattern)
        self.slot = QComboBox()
        for s in core.SLOTS:
            n = names.get(s, "")
            self.slot.addItem(T("Profil {s} – {n}").format(s=s, n=n) if n else T("Profil {s}").format(s=s), s)
        self.slot.setCurrentIndex(max(0, self.slot.findData(slot)))
        f.addRow(T("Profil:"), self.slot)
        lay.addLayout(f)
        if last_program:
            take = QPushButton(icon("edit-paste"), T("Zuletzt erkanntes Programm übernehmen: {p}").format(p=last_program))
            take.clicked.connect(lambda: self.pattern.setText(last_program))
            lay.addWidget(take)
        lay.addWidget(hint(T("Die Regel gilt, wenn dieser Text in der Fensterklasse des aktiven Programms vorkommt "
                             "(Groß-/Kleinschreibung egal). Die Klasse siehst du im Reiter „Automatik“ unter "
                             "„Zuletzt erkannt“.")))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Abbrechen"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def result_rule(self):
        return self.pattern.text().strip(), self.slot.currentData()


class EventThread(QThread):
    """Listens in the background for messages from the mouse (profile change on the mouse, DPI level, wireless status)."""
    got = pyqtSignal(dict)

    def __init__(self, path):
        super().__init__()
        self.path = path
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            lis = core.EventListener(self.path)
        except core.DeviceError as e:
            log.warning("Ereignisse: %s", e)
            return
        try:
            while not self._stop:
                try:
                    raw = lis.read(0.5)
                except core.DeviceError:
                    break
                if raw:
                    log.debug("Roh-Ereignis: %s", bytes(raw).hex(" "))
                d = core.parse_event(raw) if raw else None
                if d:
                    self.got.emit(d)
        finally:
            lis.close()


class LogDialog(QDialog):
    """Window for the log (opened from the info window). Reports showing/hiding to the main window."""

    def __init__(self, parent, content, on_show, on_hide):
        super().__init__(parent)
        self.setWindowTitle(T("Log"))
        self.setWindowIcon(parent.windowIcon())
        self.resize(860, 540)
        lay = QVBoxLayout(self)
        lay.addWidget(content)
        self._on_show, self._on_hide = on_show, on_hide

    def showEvent(self, ev):
        super().showEvent(ev)
        self._on_show()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._on_hide()


class PageDialog(QDialog):
    """Separate window for page content (settings, info). Size follows from the content."""

    def __init__(self, parent, title, content, on_show=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(parent.windowIcon())
        lay = QVBoxLayout(self)
        lay.addWidget(content)
        self._on_show = on_show

    def showEvent(self, ev):
        super().showEvent(ev)
        self.setFixedSize(self.sizeHint().expandedTo(self.minimumSizeHint()))
        if self._on_show:
            self._on_show()


class Window(QMainWindow):
    def __init__(self, demo=None):
        super().__init__()
        self.demo = demo
        self.worker = None
        self._workers = set()                 # threads live until they have really ended
        self.loaded_ok = False                # profile was read from the mouse
        self._loading = False                 # a profile is being read right now
        self._load_gen = 0                    # results of older read attempts are ignored
        self._retries = 0
        self.retry_timer = QTimer(self)       # tries again while the mouse sleeps
        self.retry_timer.setSingleShot(True)
        self.retry_timer.timeout.connect(self.retry_load)
        self.events = None                    # listener for messages from the mouse
        self.wireless = None                  # wireless: True connected, False disconnected, None unknown
        self.live = {}
        self._quitting = False
        self.tray = None
        self.orig = bytearray(core.FACTORY_PROFILE)
        self.orig_name = ""
        self.orig_macros = {}     # button -> (Macro, raw bytes), read from the device
        self.macros = {}          # button -> Macro (edited)
        self.entries = [bytes(e) for e in core.BUTTON_DEFAULT]
        self.setWindowTitle("R.A.T. DWS")
        svg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packaging", "ratdws.svg")
        self.setWindowIcon(QIcon.fromTheme("ratdws", QIcon(svg)))

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        top = QHBoxLayout()
        self.dev_lbl = QLabel(T("Maus:"))
        self.dev_cb = QComboBox()
        self.dev_cb.setToolTip(T("Mehrere Mäuse angeschlossen: Welche soll bearbeitet werden?"))
        self.dev_cb.activated.connect(lambda _i: self.choose_device(self.dev_cb.currentData()))
        self.dev_lbl.setVisible(False)                      # only visible when several mice are present
        self.dev_cb.setVisible(False)
        top.addWidget(self.dev_lbl)
        top.addWidget(self.dev_cb)
        self.slot = QComboBox()
        self.slot.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.slot.setMinimumContentsLength(22)
        for s in core.SLOTS:
            self.slot.addItem(T("Profil {s}").format(s=s), s)
        self._slot_prev = 0
        self.slot.currentIndexChanged.connect(self.on_slot_changed)
        self.btn_rename = QToolButton()
        self.btn_rename.setIcon(icon("document-edit"))
        self.btn_rename.setToolTip(T("Profil umbenennen"))
        self.btn_rename.clicked.connect(self.rename_profile)
        top.addWidget(self.btn_rename)
        top.addWidget(self.slot)
        self.btn_active = QToolButton()
        self.btn_active.setIcon(icon("media-playback-start"))
        self.btn_active.setToolTip(T("Auf Maus aktivieren"))
        self.btn_active.clicked.connect(self.set_active)
        top.addWidget(self.btn_active)
        top.addStretch()
        self.btn_reset = QPushButton(icon("edit-undo"), T("Werkseinstellung"))
        self.btn_reset.clicked.connect(self.factory)
        self.btn_reload = QToolButton()
        self.btn_reload.setIcon(icon("view-refresh"))
        self.btn_reload.setToolTip(T("Neu laden"))
        self.btn_reload.clicked.connect(lambda: self.discard_ok() and self.reload(force=True))
        for b in (self.btn_reset, self.btn_reload):
            top.addWidget(b)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        root.addLayout(top)                                  # profile and actions at the bottom
        self.buttons_tab = self._buttons()
        self.tabs.addTab(self.buttons_tab, icon("input-mouse"), T("Tasten"))
        self.tabs.addTab(self._sensor(), icon("preferences-system"), "Sensor")
        self.name.textChanged.connect(self.refresh_slot_texts)
        self.macro_tab = MacroLibraryTab()
        self.macro_tab.assign.connect(self.assign_macro)
        self.tabs.addTab(self.macro_tab, icon("document-multiple"), T("Makros"))
        self.tabs.addTab(self._backup_tab(), icon("document-save"), T("Sicherung"))
        self.tabs.addTab(self._auto_tab(), icon("window"), T("Automatik"))
        self.settings_dialog = PageDialog(self, T("Einstellungen"), self._settings())
        self.settings_dialog.finished.connect(lambda _r: self.load_settings_ui())   # closing = discard
        self.log_dialog = LogDialog(self, self._log_tab(), self.on_log_shown, self.on_log_hidden)
        self.info_dialog = PageDialog(self, T("Info"), self._info_tab(),
                                      lambda: None if self._workers else self.refresh_info())
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.refresh_info_static()

        self.changes = QLabel()
        self.btn_apply = QPushButton(icon("document-save"), T("Anwenden"))
        self.btn_apply.setToolTip(T("Auf Maus anwenden"))
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self.apply)
        top.insertWidget(top.indexOf(self.btn_reset), self.btn_apply)
        self.statusBar().setSizeGripEnabled(False)
        self.live_lbl = QLabel()
        self.conn_lbl = QLabel()
        self.statusBar().addWidget(self.conn_lbl, 1)            # left; messages cover it only briefly
        self.statusBar().addPermanentWidget(self.changes)
        self.statusBar().addPermanentWidget(self.live_lbl)
        for ic, tip, dlg in (("configure", T("Einstellungen"), self.settings_dialog),
                             ("help-about", T("Info"), self.info_dialog)):
            b = QToolButton()
            b.setIcon(icon(ic))
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(lambda _c=False, d=dlg: (d.show(), d.raise_(), d.activateWindow()))
            self.statusBar().addPermanentWidget(b)
        self.statusBar().showMessage("")
        self.fit_window()
        self.setup_tray()
        self.refresh_devices()
        self.setup_auto()
        self.start_events()
        self.event_timer = QTimer(self)                  # restart the listener in case the mouse was briefly gone
        self.event_timer.setInterval(3000)
        self.event_timer.timeout.connect(self.start_events)
        self.event_timer.start()
        QTimer.singleShot(0, self.reload)

    def showEvent(self, ev):
        super().showEvent(ev)
        QTimer.singleShot(0, self.retry_now)          # the user wants to see the profile: do not wait for the timer

    def _settings(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        box = QGroupBox(T("Sprache"))
        f = QFormLayout(box)
        self.lang_cb = QComboBox()
        for code, label in (("system", T("System")), ("de", "Deutsch"), ("en", "English")):
            self.lang_cb.addItem(label, code)
        self.lang_cb.setCurrentIndex(self.lang_cb.findData(saved()))
        self.lang_cb.activated.connect(self.change_language)       # only when chosen by the user
        self.lang_cb.setToolTip(T("Nach dem Wechsel startet das Fenster neu."))
        f.addRow(T("Sprache:"), self.lang_cb)
        lay.addWidget(box)

        box = QGroupBox(T("Maus"))
        f = QFormLayout(box)
        self.dev_set_cb = QComboBox()
        self.dev_set_cb.activated.connect(lambda _i: self.choose_device(self.dev_set_cb.currentData()))
        rescan = QPushButton(icon("view-refresh"), T("Neu suchen"))
        rescan.clicked.connect(lambda: (self.refresh_devices(), self.reload(force=True)))
        row = QHBoxLayout()
        row.addWidget(self.dev_set_cb, 1)
        row.addWidget(rescan)
        self.dev_set_cb.setToolTip(T("Bei mehreren Mäusen merkt sich die Auswahl den USB-Anschluss."))
        f.addRow(T("Maus:"), row)
        lay.addWidget(box)

        box = QGroupBox(T("Benachrichtigungen"))
        g = QGridLayout(box)
        self.notify_cbs = {}
        self.notify_secs = {}
        for i, (key, label, default) in enumerate((("profile", T("Profilwechsel"), True), ("dpi", T("DPI-Stufe"), False),
                                                   ("wireless", T("Funkverbindung"), True))):
            cb = QCheckBox(label)
            cb.toggled.connect(self.settings_changed)
            self.notify_cbs[key] = cb
            sp = QSpinBox()
            sp.setRange(0, 60)
            sp.setSuffix(" s")
            sp.setSpecialValueText(T("Standard (KDE)"))
            sp.setToolTip(T("Anzeigedauer in Sekunden; 0 = Einstellung des Desktops (KDE)."))
            sp.valueChanged.connect(self.settings_changed)
            self.notify_secs[key] = sp
            g.addWidget(cb, i, 0)
            g.addWidget(QLabel(T("Anzeigedauer:")), i, 1)
            g.addWidget(sp, i, 2)
        test = QPushButton(icon("preferences-desktop-notification"), T("Testen"))
        test.clicked.connect(self.test_notification)
        g.setColumnStretch(3, 1)
        g.addWidget(test, 0, 4)
        lay.addWidget(box)

        box = QGroupBox(T("Tray-Symbol"))
        v = QVBoxLayout(box)
        self.tray_cb = QCheckBox(T("Tray-Symbol anzeigen"))
        self.tray_close_cb = QCheckBox(T("Beim Schließen des Fensters im Tray weiterlaufen"))
        v.addWidget(self.tray_cb)
        v.addWidget(self.tray_close_cb)
        self.autostart_cb = QCheckBox(T("Beim Anmelden automatisch starten (minimiert im Tray, falls aktiv)"))
        self.tray_cb.toggled.connect(self.settings_changed)
        self.tray_close_cb.toggled.connect(self.settings_changed)
        self.autostart_cb.toggled.connect(self.settings_changed)
        v.addWidget(self.autostart_cb)
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_cb.setToolTip(T("Auf diesem System ist kein Tray verfügbar."))
        lay.addWidget(box)

        lay.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        self.set_save_btn = QPushButton(icon("document-save"), T("Speichern"))
        self.set_cancel_btn = QPushButton(icon("dialog-cancel"), T("Abbrechen"))
        self.set_save_btn.clicked.connect(self.save_settings_ui)
        self.set_cancel_btn.clicked.connect(self.cancel_settings_ui)
        row.addWidget(self.set_save_btn)
        row.addWidget(self.set_cancel_btn)
        lay.addLayout(row)
        self.set_save_btn.setEnabled(False)               # Cancel stays available: it also closes the window
        return w

    def _stored_settings(self):
        s = QSettings("ratdws", "ratdws")
        d = {"tray": s.value("tray_enabled", False, type=bool), "tray_close": s.value("tray_close", True, type=bool),
             "autostart": os.path.exists(AUTOSTART_FILE)}
        for key, default in (("profile", True), ("dpi", False), ("wireless", True)):
            d["n_" + key] = s.value("notify_" + key, default, type=bool)
            d["s_" + key] = s.value("notify_secs_" + key, 0, type=int)
        return d

    def _shown_settings(self):
        d = {"tray": self.tray_cb.isChecked(), "tray_close": self.tray_close_cb.isChecked(),
             "autostart": self.autostart_cb.isChecked()}
        for key in self.notify_cbs:
            d["n_" + key] = self.notify_cbs[key].isChecked()
            d["s_" + key] = self.notify_secs[key].value()
        return d

    def settings_changed(self, *_):
        """Save/Cancel only make sense while the page differs from what is stored."""
        dirty = self._shown_settings() != self._stored_settings()
        self.set_save_btn.setEnabled(dirty)
        self.tray_close_cb.setEnabled(self.tray_cb.isChecked() and QSystemTrayIcon.isSystemTrayAvailable())

    def load_settings_ui(self):
        """Cancel: show the stored values again."""
        d = self._stored_settings()
        widgets = [(self.tray_cb, "tray"), (self.tray_close_cb, "tray_close"), (self.autostart_cb, "autostart")]
        widgets += [(self.notify_cbs[k], "n_" + k) for k in self.notify_cbs]
        for w, key in widgets:
            w.blockSignals(True)
            w.setChecked(d[key])
            w.blockSignals(False)
        for k, sp in self.notify_secs.items():
            sp.blockSignals(True)
            sp.setValue(d["s_" + k])
            sp.blockSignals(False)
        self.settings_changed()

    def cancel_settings_ui(self):
        self.load_settings_ui()
        self.settings_dialog.close()

    def save_settings_ui(self):
        d = self._shown_settings()
        s = QSettings("ratdws", "ratdws")
        for key in self.notify_cbs:
            s.setValue("notify_" + key, d["n_" + key])
            s.setValue("notify_secs_" + key, d["s_" + key])
        if d["autostart"] != os.path.exists(AUTOSTART_FILE):
            set_autostart(d["autostart"])
        self.apply_tray()                                    # stores the tray options as well
        s.sync()
        self.settings_changed()
        self.settings_dialog.close()

    # ---- log tab
    def _log_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.crash_lbl = QLabel(T("⚠ Der letzte Lauf des Programms endete unsauber (Absturz?). "
                                  "Details stehen im Absturzbericht."))
        self.crash_lbl.setWordWrap(True)
        self.crash_lbl.setStyleSheet("color: #da4453; font-weight: bold;")
        self.crash_lbl.setVisible(rlog.previous_crash)
        lay.addWidget(self.crash_lbl)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.log_view, 1)

        row = QHBoxLayout()
        for label, ic, fn in ((T("Aktualisieren"), "view-refresh", self.refresh_log),
                              (T("Kopieren"), "edit-copy", self.copy_log),
                              (T("Absturzbericht …"), "dialog-warning", self.show_crash),
                              (T("Log leeren"), "edit-clear", self.clear_log),
                              (T("Ordner öffnen"), "folder-open", self.open_state_dir)):
            b = QPushButton(icon(ic), label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        opts = QHBoxLayout()
        s = QSettings("ratdws", "ratdws")
        self.log_only_cb = QCheckBox(T("Nur Warnungen und Fehler"))
        self.log_only_cb.toggled.connect(self.refresh_log)
        self.log_auto_cb = QCheckBox(T("Automatisch aktualisieren"))
        self.log_auto_cb.setChecked(True)
        self.log_auto_cb.toggled.connect(lambda on: self.log_timer.start() if on and self.log_dialog.isVisible()
                                         else self.log_timer.stop())
        self.log_debug_cb = QCheckBox(T("Ausführlich (Debug)"))
        self.log_debug_cb.setToolTip(T("Schreibt zusätzlich jeden Befehl an die Maus ins Log. Das Log wird dadurch sehr groß."))
        self.log_debug_cb.setChecked(s.value("debug_log", False, type=bool))
        self.log_debug_cb.toggled.connect(self.set_debug_log)
        for cb in (self.log_only_cb, self.log_auto_cb, self.log_debug_cb):
            opts.addWidget(cb)
        opts.addStretch()
        lay.addLayout(opts)
        lay.addWidget(hint(T("Logdatei: {p}").format(p=rlog.LOG_FILE)))
        self.log_timer = QTimer(self)
        self.log_timer.setInterval(2000)
        self.log_timer.timeout.connect(self.refresh_log)
        self._log_last = None
        return w

    def show_log(self):
        self.log_dialog.show()
        self.log_dialog.raise_()
        self.log_dialog.activateWindow()

    def on_log_shown(self):
        self.refresh_log()
        if self.log_auto_cb.isChecked():
            self.log_timer.start()

    def on_log_hidden(self):
        self.log_timer.stop()

    def refresh_log(self, *_):
        text = rlog.read_tail(2000, only_problems=self.log_only_cb.isChecked())
        if text == self._log_last:
            return
        self._log_last = text
        bar = self.log_view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        self.log_view.setPlainText(text or T("(Das Log ist noch leer.)"))
        if at_end:
            bar.setValue(bar.maximum())

    def copy_log(self):
        QApplication.clipboard().setText(self.log_view.toPlainText())
        self.statusBar().showMessage(T("Log in die Zwischenablage kopiert."))

    def show_crash(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(T("Absturzbericht"))
        dlg.resize(700, 420)
        lay = QVBoxLayout(dlg)
        edit = QPlainTextEdit(rlog.read_crash() or T("Kein Absturzbericht vorhanden."))
        edit.setReadOnly(True)
        edit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(edit)
        lay.addWidget(hint(T("Ein Absturzbericht entsteht nur bei harten Abstürzen (z. B. SIGABRT). "
                             "Fehlermeldungen von Qt stehen zusätzlich im Log.")))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject)
        bb.button(QDialogButtonBox.StandardButton.Close).setText(T("Schließen"))
        bb.button(QDialogButtonBox.StandardButton.Close).clicked.connect(dlg.accept)
        lay.addWidget(bb)
        dlg.exec()

    def clear_log(self):
        if ask(self, T("Log leeren"), T("Log und Absturzbericht löschen?")) == QMessageBox.StandardButton.Yes:
            rlog.clear()
            self.crash_lbl.setVisible(False)
            self._log_last = None
            self.refresh_log()

    def open_state_dir(self):
        os.makedirs(rlog.STATE_DIR, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(rlog.STATE_DIR))

    def set_debug_log(self, on):
        QSettings("ratdws", "ratdws").setValue("debug_log", on)
        rlog.set_debug(on)
        log.info("Ausführliches Log %s", "an" if on else "aus")

    # ---- info window
    def _info_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(6)

        def value(text="", wrap=True):
            l = QLabel(text)
            l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            l.setWordWrap(wrap)
            return l

        def capsule(title):
            """Own frame ("capsule") with a tight row-spacing list."""
            box = QGroupBox(title)
            form = QFormLayout(box)
            form.setVerticalSpacing(2)
            form.setContentsMargins(10, 6, 10, 6)
            lay.addWidget(box)
            return form

        home = os.path.expanduser("~")
        short = lambda p: ("~" + p[len(home):]) if p.startswith(home) else p

        self.info = {}
        f = capsule(T("Programm"))
        for key, label, text in (("version", T("Version:"), f"{core.VERSION}"),
                                 ("python", "Python:", sys.version.split()[0]),
                                 ("qt", "Qt / PyQt:", f"{QT_VERSION_STR} / {PYQT_VERSION_STR}"),
                                 ("platform", T("Fenstersystem:"), QGuiApplication.platformName()),
                                 ("lang", T("Sprache:"), "")):
            self.info[key] = value(text)
            if key not in ("platform", "lang"):                   # only for "copy system info", not as a row
                f.addRow(label, self.info[key])

        link = QLabel(f'<a href="{REPO_URL}">{REPO_URL.split("//", 1)[1]}</a>')
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        f.addRow(T("Projekt:"), link)

        f = capsule(T("Maus"))
        for key, label in (("status", T("Status:")), ("node", T("Gerät:")),
                           ("port", T("Anschluss:")), ("fw", T("Firmware Maus:")),
                           ("dongle", T("Firmware Dongle:")), ("active", T("Aktives Profil:"))):
            self.info[key] = value("–")
            if key == "status":                                   # refresh button in the same row
                btn = QPushButton(icon("view-refresh"), T("Aktualisieren"))
                btn.clicked.connect(self.refresh_info)
                row = QHBoxLayout()
                row.addWidget(self.info[key], 1)
                row.addWidget(btn)
                f.addRow(label, row)
            else:
                f.addRow(label, self.info[key])

        f = capsule(T("Dateien und Ordner"))
        paths = (("backups", T("Backups:"), core.backup_dir()),
                 ("macros", T("Makro-Bibliothek:"), lib.MACRO_DIR),
                 ("log", T("Logdatei:"), rlog.LOG_FILE),
                 ("settings", T("Einstellungen:"), QSettings("ratdws", "ratdws").fileName()))
        for key, label, path in paths:
            self.info[key] = value(short(path), wrap=False)               # one line, ~ for home
            self.info[key].setToolTip(path)
            f.addRow(label, self.info[key])

        if rlog.previous_crash:
            warn = QLabel(T("⚠ Der letzte Lauf des Programms endete unsauber (Absturz?). "
                            "Details stehen im Absturzbericht."))
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #da4453; font-weight: bold;")
            lay.addWidget(warn)
        lay.addWidget(hint(T("Inoffizielles Linux-Programm für die Mad Catz R.A.T. DWS. Keine Verbindung zu Mad Catz "
                             "oder Saitek.") + " " + T(DISCLAIMER)))
        lay.addWidget(hint(T("Lizenz: GNU General Public License Version 3 (GPL-3.0-or-later). Freie Software, "
                             "ohne Gewähr. Den Lizenztext findest du in der Datei LICENSE.")))
        row = QHBoxLayout()
        copy = QPushButton(icon("edit-copy"), T("Systeminfo kopieren"))
        copy.clicked.connect(self.copy_info)
        row.addWidget(copy)
        show = QPushButton(icon("text-x-log"), T("Log anzeigen …"))
        show.clicked.connect(self.show_log)
        row.addWidget(show)
        row.addStretch()
        lay.addLayout(row)
        lay.addStretch()
        return w

    def refresh_info(self, *_):
        self.info["lang"].setText({"de": "Deutsch", "en": "English"}.get(LANG, LANG)
                                  + (T(" (Systemsprache)") if saved() == "system" else ""))
        if self.demo:
            self.info["status"].setText(T("Demo-Modus (keine Maus)"))
            return

        def job():
            try:
                m = core.Mouse()
            except core.DeviceError as e:
                return {"error": str(e)}
            try:
                mf, df = m.fw()
                return {"node": m.path, "fw": mf, "dongle": df, "active": m.active()}
            finally:
                m.close()

        def done(r):
            self.set_ui(True)
            if "error" in r:
                self.info["status"].setText(T("Nicht verbunden: {e}").format(e=r["error"]))
                for k in ("node", "port", "fw", "dongle", "active"):
                    self.info[k].setText("–")
                return
            self.info["status"].setText(T("Verbunden"))
            self.info["node"].setText(f"{r['node']}  ({T('USB-ID')} {core.USB_ID})")
            dev = next((d for d in core.find_devices() if d["path"] == r["node"]), {})
            self.info["port"].setText(dev.get("phys") or "–")
            hexs = lambda v: f"0x{v:02x} ({v})" if v is not None else "–"
            self.info["fw"].setText(hexs(r["fw"]))
            self.info["dongle"].setText(hexs(r["dongle"]))
            self.info["active"].setText(str(r["active"]))
        self.run(job, done, T("Lese Geräteinfo …"))

    def refresh_info_static(self):
        self.info["lang"].setText({"de": "Deutsch", "en": "English"}.get(LANG, LANG)
                                  + (T(" (Systemsprache)") if saved() == "system" else ""))
        self.info["status"].setText(T("Demo-Modus (keine Maus)") if self.demo else "–")

    def copy_info(self):
        lines = [f"R.A.T. DWS {core.VERSION}"]
        for key in ("python", "qt", "platform", "lang", "status", "node", "port", "fw", "dongle", "active"):
            lines.append(f"{key}: {self.info[key].text()}")
        QApplication.clipboard().setText("\n".join(lines))
        self.statusBar().showMessage(T("Systeminfo in die Zwischenablage kopiert."))

    def on_tab_changed(self, i):
        w = self.tabs.widget(i)
        if w is self.macro_tab:
            self.macro_tab.refresh()

    # ---- "Automatik" tab: switch profile by active program
    def _auto_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.auto_cb = QCheckBox(T("Profil automatisch nach dem aktiven Programm wechseln"))
        lay.addWidget(self.auto_cb)
        self.auto_tree = QTreeWidget()
        self.auto_tree.setColumnCount(2)
        self.auto_tree.setHeaderLabels([T("Programm (Fensterklasse)"), T("Profil")])
        self.auto_tree.setRootIsDecorated(False)
        self.auto_tree.setAlternatingRowColors(True)
        self.auto_tree.setMinimumHeight(110)
        self.auto_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.auto_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.auto_tree.itemDoubleClicked.connect(lambda *_: self.edit_rule())
        lay.addWidget(self.auto_tree, 1)
        row = QHBoxLayout()
        for ic, label, fn in (("list-add", T("Hinzufügen …"), self.add_rule),
                              ("document-edit", T("Bearbeiten …"), self.edit_rule),
                              ("list-remove", T("Entfernen"), self.remove_rule)):
            b = QPushButton(icon(ic), label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        drow = QHBoxLayout()
        drow.addWidget(QLabel(T("Wenn kein Programm passt:")))
        self.auto_default_cb = QComboBox()
        self.auto_default_cb.addItem(T("Profil nicht wechseln"), 0)
        for s in core.SLOTS:
            self.auto_default_cb.addItem(T("Profil {s}").format(s=s), s)
        drow.addWidget(self.auto_default_cb)
        drow.addStretch()
        lay.addLayout(drow)
        self.auto_seen = QLabel()
        self.auto_seen.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.auto_seen)
        return w

    def setup_auto(self):
        s = QSettings("ratdws", "ratdws")
        self.auto_rules = []
        try:
            self.auto_rules = [(str(p), int(n)) for p, n in json.loads(s.value("auto_rules", "[]", type=str))]
        except (ValueError, TypeError):
            pass
        self.auto_cb.setChecked(s.value("auto_enabled", False, type=bool))
        self.auto_default_cb.setCurrentIndex(max(0, self.auto_default_cb.findData(s.value("auto_default", 0, type=int))))
        self.last_foreign = ("", "")
        self.auto_target = None
        self.watcher = watch.WindowWatcher(self)
        self.watcher.changed.connect(self.on_window)
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.timeout.connect(self.do_auto_switch)
        self.refresh_rules()
        self.auto_cb.toggled.connect(self.apply_auto)
        self.auto_default_cb.activated.connect(lambda _i: self.save_auto())
        self.apply_auto()

    def save_auto(self):
        s = QSettings("ratdws", "ratdws")
        s.setValue("auto_rules", json.dumps([list(r) for r in self.auto_rules]))
        s.setValue("auto_enabled", self.auto_cb.isChecked())
        s.setValue("auto_default", self.auto_default_cb.currentData())

    def apply_auto(self, *_):
        on = self.auto_cb.isChecked() and not self.demo
        if on:
            if not self.watcher.start():
                self.auto_cb.blockSignals(True)
                self.auto_cb.setChecked(False)
                self.auto_cb.blockSignals(False)
                self.statusBar().showMessage(T("Die Fensterüberwachung geht hier nicht (KDE nötig)."))
                on = False
        elif self.watcher.running and not self.auto_cb.isChecked():
            self.watcher.stop()
        if not on and self.demo:
            self.watcher.stop()
        self.save_auto()
        self.show_seen()

    def show_seen(self):
        cls, title = self.last_foreign
        self.auto_seen.setText(T("Zuletzt erkannt: {c}").format(c=f"{cls} – {title[:50]}") if cls
                               else T("Zuletzt erkannt: (noch nichts)"))

    def refresh_rules(self):
        self.auto_tree.clear()
        names = getattr(self, "names", {})
        for p, n in self.auto_rules:
            label = T("Profil {s} – {n}").format(s=n, n=names[n]) if names.get(n) else T("Profil {s}").format(s=n)
            self.auto_tree.addTopLevelItem(QTreeWidgetItem([p, label]))

    def _rule_dialog(self, pattern="", slot=1):
        dlg = RuleDialog(self, self.last_foreign[0], getattr(self, "names", {}), pattern, slot)
        return dlg.result_rule() if dlg.exec() else None

    def add_rule(self):
        r = self._rule_dialog()
        if r and r[0]:
            self.auto_rules.append(r)
            self.refresh_rules()
            self.save_auto()

    def edit_rule(self):
        i = self.auto_tree.indexOfTopLevelItem(self.auto_tree.currentItem())
        if i < 0:
            return
        r = self._rule_dialog(*self.auto_rules[i])
        if r and r[0]:
            self.auto_rules[i] = r
            self.refresh_rules()
            self.save_auto()

    def remove_rule(self):
        i = self.auto_tree.indexOfTopLevelItem(self.auto_tree.currentItem())
        if i >= 0:
            del self.auto_rules[i]
            self.refresh_rules()
            self.save_auto()

    def on_window(self, cls, title):
        """KWin reports a newly active window."""
        if cls == "ratdws":                                        # separate window: do nothing
            return
        self.last_foreign = (cls, title)
        self.show_seen()
        if not self.auto_cb.isChecked() or self.demo:
            return
        target = match_rule(self.auto_rules, cls) or self.auto_default_cb.currentData() or None
        log.debug("Fenster %s -> Profil %s", cls, target)
        if target and target != getattr(self, "active_slot", None):
            self.auto_target = (target, cls)
            self.auto_timer.start(400)                             # wait briefly in case of fast switching

    def do_auto_switch(self):
        if not self.auto_target:
            return
        if self._workers:                                          # mouse busy right now: try again shortly
            self.auto_timer.start(600)
            return
        target, cls = self.auto_target
        self.auto_target = None
        if target == getattr(self, "active_slot", None):
            return
        log.info("Automatischer Profilwechsel: %s -> Profil %d", cls, target)
        self.statusBar().showMessage(T("Automatisch: Profil {s} für {c}").format(s=target, c=cls), 5000)
        self.activate_profile(target, quiet=True)

    # ---- "Sicherung" tab
    def _backup_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(6)

        def capsule(title, buttons, tip=""):
            """Capsule like in the info window; buttons in two equally wide columns, explanation as tooltip."""
            box = QGroupBox(title)
            if tip:
                box.setToolTip(tip)
            grid = QGridLayout(box)
            grid.setContentsMargins(10, 6, 10, 8)
            for i, (ic, label, fn) in enumerate(buttons):
                b = QPushButton(icon(ic), label)
                b.clicked.connect(fn)
                grid.addWidget(b, i // 2, i % 2)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            lay.addWidget(box)
            return grid

        capsule(T("Alle Profile"),
                (("document-save-as", T("Sichern …"), self.backup_all),
                 ("document-revert", T("Wiederherstellen …"), self.restore_all)),
                T("Speichert Profil 1 bis 4 mit Namen und den benutzten Makros in einer Datei. "
                  "Vor dem Zurückspielen legt das Programm automatisch ein Backup an."))
        capsule(T("Aktuelles Profil"),
                (("document-export", T("Exportieren …"), self.export_profile),
                 ("document-import", T("Importieren …"), self.import_profile),
                 ("view-refresh", T("Komplett neu schreiben …"), self.rewrite_profile)),
                T("Mit einer Profildatei lässt sich ein Profil auf einem anderen Rechner oder einer anderen Maus "
                  "verwenden."))
        grid = capsule(T("Automatische Backups"),
                       (("folder-open", T("Ordner öffnen"), self.open_backup_dir),),
                       T("Vor jedem Schreiben auf die Maus wird der alte Zustand gesichert."))
        home = os.path.expanduser("~")
        path = core.backup_dir()
        where = QLabel(("~" + path[len(home):]) if path.startswith(home) else path)
        where.setEnabled(False)
        where.setToolTip(path)
        where.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        grid.addWidget(where, 0, 1)
        keep = QSpinBox()
        keep.setRange(3, 100)
        keep.setValue(core.BACKUP_KEEP)
        keep.setToolTip(T("Ältere Backups werden automatisch gelöscht. Der Ausgangszustand jedes Profils bleibt zusätzlich immer erhalten."))

        def set_keep(n):
            QSettings("ratdws", "ratdws").setValue("backup_keep", n)
            core.BACKUP_KEEP = n
            core._prune_backups()
        keep.valueChanged.connect(set_keep)
        row = QHBoxLayout()
        row.addWidget(QLabel(T("Backups behalten:")))
        row.addWidget(keep)
        row.addStretch()
        grid.addLayout(row, 1, 0, 1, 2)
        lay.addStretch()
        return w

    def rewrite_profile(self):
        if ask(self, T("Profil komplett neu schreiben"),
               T("Alle Werte von Profil {slot} werden neu auf die Maus geschrieben, auch die unveränderten, samt "
                 "Name und Makros. Vorher wird automatisch ein Backup angelegt. Fortfahren?")
               .format(slot=self.slot_no())) == QMessageBox.StandardButton.Yes:
            self.apply(full=True)

    def open_backup_dir(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(core.backup_dir()))

    def _pick_file(self, save, title, default):
        flt = T("Sicherung (*.json)")
        if save:
            path, _ = QFileDialog.getSaveFileName(self, title, default, flt)
            return (path + ".json" if path and not path.endswith(".json") else path)
        path, _ = QFileDialog.getOpenFileName(self, title, os.path.expanduser("~"), flt)
        return path

    def _run_backup(self, job, text, done_text):
        def ok(_r):
            self._flash = done_text                     # shown after reloading instead of "Verbunden"
            self.reload(force=True)
        self.run(job, ok, text)

    def backup_all(self):
        import datetime
        path = self._pick_file(True, T("Alle Profile sichern"), os.path.join(
            os.path.expanduser("~"), f"ratdws-sicherung-{datetime.date.today().isoformat()}.json"))
        if not path:
            return

        def job():
            m = core.Mouse()
            try:
                bk.save_file(path, bk.export_slots(m))
            finally:
                m.close()
        self.run(job, lambda _r: (self.set_ui(True), self.statusBar().showMessage(
            T("Gesichert: {p}").format(p=path))), T("Sichere alle Profile …"))

    def restore_all(self):
        path = self._pick_file(False, T("Sicherung wiederherstellen"), "")
        if not path:
            return
        try:
            d = bk.load_file(path)
        except (OSError, ValueError, TypeError) as e:
            QMessageBox.warning(self, T("Fehler"), str(e))
            return
        slots = ", ".join(sorted(d["profiles"]))
        if not self.confirm_discard(T("Sicherung wiederherstellen")) or ask(
                self, T("Sicherung wiederherstellen"),
                T("Profile {slots} auf der Maus mit dem Stand der Datei überschreiben?\n\nVorher wird automatisch "
                  "ein Backup angelegt.").format(slots=slots)) != QMessageBox.StandardButton.Yes:
            return

        def job():
            m = core.Mouse()
            try:
                bk.restore(m, d)
            finally:
                m.close()
        self._run_backup(job, T("Stelle Profile wieder her …"), T("Sicherung wiederhergestellt."))

    def export_profile(self):
        slot = self.slot_no()
        path = self._pick_file(True, T("Profil exportieren"), os.path.join(
            os.path.expanduser("~"), f"ratdws-profil{slot}.json"))
        if not path:
            return

        def job():
            m = core.Mouse()
            try:
                bk.save_file(path, bk.export_slots(m, [slot]))
            finally:
                m.close()
        self.run(job, lambda _r: (self.set_ui(True), self.statusBar().showMessage(
            T("Exportiert: {p}").format(p=path))), T("Exportiere Profil {slot} …").format(slot=slot))

    def import_profile(self):
        slot = self.slot_no()
        path = self._pick_file(False, T("Profil importieren"), "")
        if not path:
            return
        try:
            d = bk.load_file(path)
        except (OSError, ValueError, TypeError) as e:
            QMessageBox.warning(self, T("Fehler"), str(e))
            return
        src = slot if str(slot) in d["profiles"] else int(sorted(d["profiles"])[0])
        if not self.confirm_discard(T("Profil importieren")) or ask(
                self, T("Profil importieren"),
                T("Profil {src} aus der Datei in Profil {slot} auf der Maus schreiben?\n\nVorher wird "
                  "automatisch ein Backup angelegt.").format(src=src, slot=slot)) != QMessageBox.StandardButton.Yes:
            return

        def job():
            m = core.Mouse()
            try:
                bk.restore(m, d, {src: slot})
            finally:
                m.close()
        self._run_backup(job, T("Importiere Profil …"), T("Profil importiert."))

    # ---- several mice
    def refresh_devices(self):
        """Looks for connected mice and fills the selection fields. Selects the remembered one, otherwise the first."""
        if self.demo:
            self.dev_lbl.setVisible(False)
            self.dev_cb.setVisible(False)
            return
        devs = core.find_devices()
        phys = [d["phys"] for d in devs]
        wanted = core.selected() or QSettings("ratdws", "ratdws").value("device_phys", "", type=str)
        choice = wanted if wanted in phys else (phys[0] if phys else None)
        core.set_selected(choice)
        for cb in (self.dev_cb, self.dev_set_cb):
            cb.blockSignals(True)
            cb.clear()
            for d in devs:
                cb.addItem(d["label"], d["phys"])
            if not devs:
                cb.addItem(T("Keine Maus gefunden."), None)
            cb.setCurrentIndex(max(0, phys.index(choice)) if choice in phys else 0)
            cb.blockSignals(False)
        many = len(devs) > 1
        self.dev_lbl.setVisible(many)
        self.dev_cb.setVisible(many)
        log.info("Mäuse gefunden: %d, gewählt: %s", len(devs), choice)

    def choose_device(self, phys):
        if phys is None or phys == core.selected():
            return
        if not self.confirm_discard(T("Maus wechseln")):
            self.refresh_devices()                       # reset the selection
            return
        core.set_selected(phys)
        QSettings("ratdws", "ratdws").setValue("device_phys", phys)
        for cb in (self.dev_cb, self.dev_set_cb):
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, cb.findData(phys)))
            cb.blockSignals(False)
        self.reload(force=True)

    def confirm_discard(self, title):
        """True if there is nothing to lose or the user wants to discard."""
        _, n, dirty, name_changed = self.pending()
        return not (n or dirty or name_changed) or ask(
            self, title, T("Ungespeicherte Änderungen gehen dabei verloren. Fortfahren?")) \
            == QMessageBox.StandardButton.Yes

    # ---- tray
    def setup_tray(self):
        self.load_settings_ui()
        self.apply_tray()

    def apply_tray(self, *_):
        s = QSettings("ratdws", "ratdws")
        s.setValue("tray_enabled", self.tray_cb.isChecked())
        s.setValue("tray_close", self.tray_close_cb.isChecked())
        available = QSystemTrayIcon.isSystemTrayAvailable()
        self.tray_cb.setEnabled(available)
        on = self.tray_cb.isChecked() and available
        self.tray_close_cb.setEnabled(on)
        if on and self.tray is None:
            self.build_tray()
        if self.tray is not None:
            self.tray.setVisible(on)
        # if the program keeps running in the tray, closing the window must not quit it
        QApplication.setQuitOnLastWindowClosed(not (on and self.tray_close_cb.isChecked()))

    def build_tray(self):
        # monochrome Breeze symbol like the other tray icons (the theme recolors it); the app icon is the fallback
        self.tray = QSystemTrayIcon(QIcon.fromTheme("input-mouse-symbolic", self.windowIcon()), self)
        self.tray.setToolTip("R.A.T. DWS")
        menu = QMenu()
        self.tray_show = menu.addAction(T("Fenster anzeigen"))
        self.tray_show.triggered.connect(self.toggle_window)
        menu.addSeparator()
        self.tray_profiles = []
        for s in core.SLOTS:
            act = menu.addAction("")
            act.triggered.connect(lambda _checked=False, s=s: self.activate_profile(s))
            self.tray_profiles.append(act)
        menu.addSeparator()
        menu.addAction(T("Beenden")).triggered.connect(self.quit_app)
        menu.aboutToShow.connect(self.refresh_tray)
        self.tray.setContextMenu(menu)
        self.tray_menu = menu                                         # keep a reference
        self.tray.activated.connect(
            lambda reason: self.toggle_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.refresh_tray()

    def refresh_tray(self):
        if self.tray is None:
            return
        self.tray_show.setText(T("Fenster verbergen") if self.isVisible() else T("Fenster anzeigen"))
        for i, s in enumerate(core.SLOTS):
            n = getattr(self, "names", {}).get(s, "")
            mark = "● " if s == getattr(self, "active_slot", None) else ""
            self.tray_profiles[i].setText(mark + (T("Profil {s} – {n} aktivieren").format(s=s, n=n) if n
                                                  else T("Profil {s} aktivieren").format(s=s)))

    def toggle_window(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    # ---- messages from the mouse ("Live" and wireless items)
    def start_events(self):
        if self.demo or (self.events is not None and self.events.isRunning()):
            return
        path = core.find_node()
        if path is None:
            return
        self.events = EventThread(path)
        self.events.got.connect(self.on_mouse_event)
        self.events.start()
        log.info("Höre auf Meldungen der Maus (%s)", path)

    def stop_events(self):
        if getattr(self, "watcher", None) is not None:
            self.watcher.stop()
        if self.events is not None:
            self.events.stop()
            self.events.wait(3000)
            self.events = None

    def on_mouse_event(self, d):
        t = d["type"]
        log.debug("Mausmeldung: %s", d)
        self.retry_now()                                        # the mouse is awake
        if t == "profile":
            self.set_active_slot(d["slot"])
            self.statusBar().showMessage(T("Profil an der Maus gewechselt: {s}").format(s=d["slot"]), 4000)
        elif t == "dpi":
            self.live["dpi"] = T("DPI: {dpi} (Stufe {lvl})").format(dpi=d["dpi"], lvl=d["level"])
            self.notify(T("DPI-Stufe {lvl}").format(lvl=d["level"]), T("{dpi} DPI").format(dpi=d["dpi"]), kind="dpi")
        elif t == "wireless":
            self.wireless = d["connected"]
            if self.tray is not None:
                self.tray.setToolTip("R.A.T. DWS" + ("" if d["connected"] else " – " + T("Funk getrennt")))
            msg = T("Funkverbindung: verbunden") if d["connected"] else T("Funkverbindung: getrennt")
            self.statusBar().showMessage(msg, 6000)
            self.notify(T("R.A.T. DWS"), msg, kind="wireless")
            if d["connected"]:
                QTimer.singleShot(1000, self.wake_events)
        self.update_live()

    def test_notification(self):
        """Shows one of the real notifications at random: profile switch, DPI level or wireless link."""
        kind = random.choice(("profile", "dpi", "wireless"))
        if kind == "profile":
            s = random.choice(core.SLOTS)
            n = getattr(self, "names", {}).get(s, "") or (self.name.text().strip() if s == self.slot_no() else "")
            self.notify(T("Profil {s} aktiv").format(s=s), n or T("Profil der Maus gewechselt"),
                        kind="profile", force=True)
        elif kind == "dpi":
            lvl = random.randrange(core.DPI_LEVELS)
            self.notify(T("DPI-Stufe {lvl}").format(lvl=lvl + 1), T("{dpi} DPI").format(dpi=self.dpi[lvl].value()),
                        kind="dpi", force=True)
        else:
            msg = random.choice((T("Funkverbindung: verbunden"), T("Funkverbindung: getrennt")))
            self.notify(T("R.A.T. DWS"), msg, kind="wireless", force=True)

    def notify(self, title, body, kind=None, force=False):
        """Notification if the kind is switched on in the settings (force: always)."""
        stored = self._stored_settings()
        if not force and not stored.get("n_" + str(kind), False):
            return
        key = (title, body)
        now = time.monotonic()
        if not force and getattr(self, "_last_note", (None, 0))[0] == key and now - self._last_note[1] < 1.5:
            return                                                   # same message twice in a row
        self._last_note = (key, now)
        secs = (self.notify_secs[kind].value() if force else stored["s_" + kind]) if kind in self.notify_secs else 0
        if not send_notification(title, body, ms=secs * 1000 or None, kind=kind):
            if self.tray is not None and self.tray.isVisible():
                self.tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, secs * 1000 or 10000)
            else:
                log.warning("Benachrichtigung nicht möglich (notify-send fehlt): %s", title)

    def wake_events(self):
        """After waking/reconnecting the mouse only sends its messages again once it got a command: send a harmless one."""
        if self._workers or self.demo:
            return

        def job():
            m = core.Mouse()
            try:
                m.active()
            finally:
                m.close()
        log.info("Maus wieder verbunden: Abfrage, damit sie wieder Meldungen sendet")
        self.run(job, lambda _r: None, "", quiet=True, fail=lambda msg: log.warning("Aufwecken fehlgeschlagen: %s", msg))

    def update_live(self):
        parts = [self.live.get("dpi", "")]
        if self.wireless is False:
            parts.append(T("Funk getrennt"))
        self.live_lbl.setText("   ·   ".join(p for p in parts if p))

    def wait_workers(self):
        self.stop_events()
        for wk in list(self._workers):
            wk.wait(10000)

    def quit_app(self):
        self._quitting = True
        self.wait_workers()
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, ev):
        if not self._quitting and self.tray is not None and self.tray.isVisible() \
                and self.tray_close_cb.isChecked():
            ev.ignore()
            self.hide()                                                # keep running in the tray
            return
        if not self._quitting and not self.discard_ok():
            ev.ignore()
            return
        self._quitting = True
        self.wait_workers()
        if self.tray is not None:
            self.tray.hide()
        super().closeEvent(ev)

    # ---- put a macro from the library on a button
    def assign_macro(self, macro):
        if not self.loaded_ok:
            QMessageBox.warning(self, T("Fehler"), T("Das Profil wurde noch nicht von der Maus gelesen. Bitte „Neu laden“."))
            return
        labels = list(core.BUTTON_LABELS)
        label, ok = QInputDialog.getItem(
            self, T("Auf Taste legen"),
            T("Auf welche Taste von Profil {slot} soll das Makro?").format(slot=self.slot_no()),
            labels, 3, False)                                           # preselected: Back
        if not ok:
            return
        i = labels.index(label)
        if i == 0 and ask(self, T("Linke Taste"),
                          T("Die linke Taste würde kein normaler Linksklick mehr sein. Dann lässt sich die Maus "
                            "schwer bedienen. Trotzdem?")) != QMessageBox.StandardButton.Yes:
            return
        self.put_macro(i, macro)

    def put_macro(self, i, macro):
        """Puts a copy of the macro on button i of the current profile (written with "Auf Maus anwenden")."""
        self.macros[i] = core.Macro(macro.name, list(macro.press), list(macro.release), macro.repeat_while_held)
        self.entries[i] = core.encode_button("macro")
        self.refresh_list()
        self.update_summary()
        self.tabs.setCurrentWidget(self.buttons_tab)
        self.btree.setCurrentItem(self.bitems[i])
        self.statusBar().showMessage(T("Makro „{name}“ liegt jetzt auf „{button}“. Mit „Auf Maus anwenden“ übertragen.")
                                     .format(name=macro.name, button=core.BUTTON_LABELS[i]))

    def change_language(self, _index):
        code = self.lang_cb.currentData()
        if code == saved():
            return
        if not self.confirm_discard(T("Sprache wechseln")):
            self.lang_cb.setCurrentIndex(self.lang_cb.findData(saved()))
            return
        set_saved(code)
        QSettings("ratdws", "ratdws").sync()
        os.execv(sys.executable, [sys.executable, "-B", *sys.argv])      # restart, the language applies from startup

    def fit_window(self):
        """Fixed window size matching the content (font/scaling of the system), without scroll bars."""
        self.refresh_list()
        n_rows = core.N_BUTTONS + len(BUTTON_GROUPS)
        row_h = self.btree.sizeHintForRow(0)
        self.btree.setMinimumHeight(n_rows * row_h + self.btree.header().sizeHint().height()
                                    + 2 * self.btree.frameWidth() + 4)
        self.btree.setMinimumWidth(320)
        for bar in (Qt.ScrollBarPolicy.ScrollBarAlwaysOff,):
            self.btree.setVerticalScrollBarPolicy(bar)
            self.btree.setHorizontalScrollBarPolicy(bar)
        self.btree.setTextElideMode(Qt.TextElideMode.ElideRight)
        hint = self.sizeHint()
        self.setFixedSize(hint)                       # size follows from the content, no fixed values

    # ---- pages
    def _general(self):
        w = QWidget()
        f = QFormLayout(w)
        self.name = QLineEdit()                  # storage for the name only; it is edited with the pencil below
        self.name.setMaxLength(32)
        self.name.setVisible(False)
        self.poll = QComboBox()
        for hz in (125, 250, 500, 1000):
            self.poll.addItem(f"{hz} Hz", hz)
        f.addRow(T("Abfragerate:"), self.poll)
        self.angle = QCheckBox(T("Angle Snapping (Geraden glätten)"))
        f.addRow("", self.angle)
        line = QFrame(); line.setFrameShape(QFrame.Shape.HLine)
        f.addRow(line)
        self.dpi = []
        for i in range(core.DPI_LEVELS):
            sp = QSpinBox()
            sp.setRange(100, 16000); sp.setSingleStep(100); sp.setSuffix(" DPI")
            self.dpi.append(sp)
            f.addRow(T("DPI-Stufe {n}:").format(n=i + 1), sp)
        for wd in (self.name, self.poll, self.angle, *self.dpi):
            sig = getattr(wd, "textChanged", None) or getattr(wd, "currentIndexChanged", None) \
                or getattr(wd, "stateChanged", None)
            (wd.valueChanged if isinstance(wd, QSpinBox) else sig).connect(self.update_summary)
        return w

    def _buttons(self):
        split = QSplitter()
        self.btree = QTreeWidget()
        self.btree.setColumnCount(2)
        self.btree.setHeaderLabels([T("Taste"), T("Funktion")])
        self.btree.setRootIsDecorated(False)
        self.btree.setUniformRowHeights(True)
        self.btree.setIndentation(14)
        self.btree.setAlternatingRowColors(True)
        self.btree.setItemsExpandable(False)
        hdr = self.btree.header()
        hdr.setStretchLastSection(True)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.bitems = {}
        for title, idxs in BUTTON_GROUPS:
            grp = QTreeWidgetItem([title])
            grp.setFlags(Qt.ItemFlag.ItemIsEnabled)          # heading: not selectable
            f = grp.font(0); f.setBold(True); grp.setFont(0, f)
            self.btree.addTopLevelItem(grp)
            grp.setFirstColumnSpanned(True)
            grp.setExpanded(True)
            for i in idxs:
                it = QTreeWidgetItem(grp, ["", ""])
                it.setData(0, Qt.ItemDataRole.UserRole, i)
                self.bitems[i] = it
        self.btree.currentItemChanged.connect(lambda cur, _prev: self.pick_button(self.item_index(cur)))
        split.addWidget(self.btree)
        right = QWidget()
        rl = QVBoxLayout(right)
        self.btitle = QLabel()
        self.btitle.setStyleSheet("font-weight: bold; font-size: 14pt;")
        rl.addWidget(self.btitle)
        self.editor = FuncEditor()
        self.editor.changed.connect(self.edited)
        self.editor.edit_macro.connect(self.open_macro)
        rl.addWidget(self.editor)
        btn = QPushButton(icon("edit-undo"), T("Taste auf Standard"))
        btn.clicked.connect(self.button_default)
        rl.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)
        split.addWidget(right)
        split.setSizes([430, 380])
        return split

    def _sensor(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(self._general())
        lay.addStretch()
        return w

    # ---- state
    def slot_no(self):
        return self.slot.currentData()

    def macro_index(self, i):
        return i + (self.slot_no() - 1) * core.N_BUTTONS

    def set_ui(self, enabled):
        for w in (self.slot, self.btn_rename, self.btn_active, self.btn_reset, self.btn_reload, self.btn_apply,
                  self.tabs, self.lang_cb):
            w.setEnabled(enabled)
        if enabled and not self.loaded_ok and not self.demo:  # nothing read yet: nothing to edit or write
            for w in (self.btn_rename, self.btn_reset, self.btn_apply):
                w.setEnabled(False)
        for i in (0, 1):                                      # buttons and sensor show the profile
            self.tabs.widget(i).setEnabled(self.loaded_ok or bool(self.demo))
        if self.demo and enabled:
            for w in (self.btn_active, self.btn_apply):
                w.setEnabled(False)

    def run(self, fn, ok, text, quiet=False, fail=None):
        """Background task. quiet: do not lock the UI; fail: own error handler."""
        if not quiet:
            self.set_ui(False)
            self.statusBar().showMessage(text)
        log.debug("Aufgabe: %s", text)
        wk = Worker(fn)
        self._workers.add(wk)                 # keep a reference: a running QThread must not be destroyed
        wk.finished.connect(lambda wk=wk: self._workers.discard(wk))
        def finished(r, ok=ok, text=text, quiet=quiet):
            try:
                ok(r)
            finally:                                             # do not leave "Lese …" showing forever
                if not quiet and self.statusBar().currentMessage() == text:
                    self.statusBar().clearMessage()                  # "Verbunden" stays permanently on the right
        wk.done.connect(finished)
        wk.failed.connect(fail or self.error)
        self.worker = wk
        wk.start()

    def error(self, msg):
        self.set_ui(True)
        self.statusBar().showMessage(T("Fehler"), 6000)
        self.conn_lbl.setText(T("Fehler"))
        log.error("Fehlermeldung an den Benutzer: %s", msg)
        QMessageBox.warning(self, T("Fehler"), msg)

    # ---- loading
    def has_changes(self):
        try:
            _, n, dirty, nm = self.pending()
        except Exception:
            return False
        return bool(n or dirty or nm)

    def discard_ok(self):
        """True if there is nothing unsaved or the user confirms discarding."""
        return self.demo or not self.loaded_ok or self.confirm_discard(T("Ungespeicherte Änderungen"))

    def on_slot_changed(self, i):
        if i != self._slot_prev and not self.discard_ok():
            self.slot.blockSignals(True)
            self.slot.setCurrentIndex(self._slot_prev)
            self.slot.blockSignals(False)
            return
        self._slot_prev = i
        self.reload()

    def reload(self, *_, force=False):
        slot = self.slot_no()
        self.loaded_ok = False
        self.retry_timer.stop()
        self._retries = 0
        if force:
            self.names = {}                                   # read everything from the mouse again
        if self.demo:
            self.fill(bytearray(open(self.demo, "rb").read()), "Demo", {}, None)
            self.conn_lbl.setText(T("Demo-Modus – ohne Maus, nichts wird gesendet."))
            self.set_ui(True)
            return

        self.load(slot)

    def load(self, slot):
        """Reads the profile. A sleeping mouse is no error: no popup, it is tried again later."""
        cached = dict(getattr(self, "names", {}))
        self._load_gen += 1
        gen = self._load_gen
        self._loading = True

        def job():
            try:
                m = core.Mouse()
                try:
                    d = bytearray(m.profile(slot))
                    macros = {}
                    for i in range(core.N_BUTTONS):
                        if core.button_get(d, i)[0] == 6:
                            raw = m.macro_read(self.macro_index(i))
                            macros[i] = (core.decode_macro(raw)[0], raw)
                    names = {s: (cached[s] if s in cached and s != slot else m.name(s)) for s in core.SLOTS}
                    return d, names[slot], macros, m.active(), names
                finally:
                    m.close()
            except core.DeviceError as e:
                return e

        def done(r):
            if gen != self._load_gen:
                return
            self._loading = False
            if isinstance(r, core.DeviceError):
                self.load_failed(str(r))
            else:
                self.loaded(r)

        def failed(msg):                                      # unexpected error: report it
            if gen == self._load_gen:
                self._loading = False
                self.error(msg)
        self.run(job, done, T("Lese Profil {slot} …").format(slot=slot), fail=failed)

    def load_failed(self, msg):
        delay = (10, 20, 30, 60)[min(self._retries, 3)]
        self._retries += 1
        log.info("Profil nicht gelesen, neuer Versuch in %d s: %s", delay, msg)
        self.set_ui(True)
        self.statusBar().clearMessage()
        self.conn_lbl.setText(T("Warte auf die Maus – bitte kurz bewegen") if core.find_node() else msg)
        self.conn_lbl.setToolTip(msg)
        self.retry_timer.start(delay * 1000)

    def retry_load(self):
        if self.loaded_ok or self._loading or self.demo:
            return
        if self._workers:                                     # another task uses the mouse
            self.retry_timer.start(2000)
            return
        self.retry_timer.stop()
        self.refresh_devices_if_missing()
        self.load(self.slot_no())

    def retry_now(self):
        if self.retry_timer.isActive():                       # only while waiting for the mouse
            self.retry_load()

    def refresh_devices_if_missing(self):
        if core.find_node() is None:                          # e.g. the dongle was plugged in later
            self.refresh_devices()

    def rename_profile(self):
        text, ok = QInputDialog.getText(self, T("Profil umbenennen"),
                                        T("Name von Profil {s} (höchstens 32 Zeichen):").format(s=self.slot_no()),
                                        text=self.name.text())
        if ok:
            self.name.setText(text.strip())                          # is written with "Auf Maus anwenden"

    def set_names(self, names):
        self.names = names
        if hasattr(self, "auto_tree"):
            self.refresh_rules()
        self.refresh_slot_texts()
        self.refresh_tray()

    def refresh_slot_texts(self):
        """Selection at the top: 'Profile 1 – name' and '●' before the profile that is active on the mouse."""
        for i, s in enumerate(core.SLOTS):
            n = getattr(self, "names", {}).get(s, "")
            if s == self.slot_no() and self.loaded_ok:
                n = self.name.text().strip()                         # already show the name that is not saved yet
            mark = "● " if s == getattr(self, "active_slot", None) else ""
            self.slot.setItemText(i, mark + (T("Profil {s} – {n}").format(s=s, n=n) if n else T("Profil {s}").format(s=s)))
        self.slot.setToolTip(T("● = auf der Maus aktives Profil"))

    def loaded(self, r):
        d, name, macros, active, names = r
        self.set_names(names)
        self.fill(d, name, macros, active)
        self.set_ui(True)
        self.conn_lbl.setText(T("Verbunden"))
        self.conn_lbl.setToolTip("")
        flash, self._flash = getattr(self, "_flash", None), None
        self.statusBar().showMessage(flash, 5000) if flash else self.statusBar().clearMessage()

    def fill(self, d, name, macros, active):
        self.loaded_ok = True
        self.orig, self.orig_name = bytearray(d), name
        self.orig_macros = macros
        self.macros = {i: v[0] for i, v in macros.items()}
        self.entries = [core.button_get(d, i) for i in range(core.N_BUTTONS)]
        self.active_slot = active
        self.refresh_slot_texts()
        self.name.setText(name)
        self.poll.setCurrentIndex(max(0, self.poll.findData(core.poll_get(d) or 125)))
        self.angle.setChecked(bool(d[core.OFF_ANGLE]))
        for i, sp in enumerate(self.dpi):
            sp.setValue(core.dpi_get(d, i)[0])
        self.refresh_list()
        i = self.cur_btn()
        self.btree.setCurrentItem(self.bitems[i])
        self.pick_button(i)
        self.update_summary()

    # ---- buttons
    @staticmethod
    def item_index(item):
        """Button number of a list entry; None for group headings."""
        return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)

    def cur_btn(self):
        i = self.item_index(self.btree.currentItem())
        return 0 if i is None else i

    def refresh_list(self):
        for i, it in self.bitems.items():
            it.setText(0, core.BUTTON_LABELS[i])
            it.setText(1, self.describe(i))
            changed = self.entries[i] != core.button_get(self.orig, i) or \
                (i in self.macros and self.macro_dirty(i))
            for col in (0, 1):
                f = it.font(col); f.setBold(changed); it.setFont(col, f)

    def describe(self, i):
        e = self.entries[i]
        if e[0] == 6:
            m = self.macros.get(i)
            return T("Makro: {name}").format(name=m.name or T("ohne Namen")) if m else T("Makro")
        return core.describe_button(e)

    def macro_dirty(self, i):
        old = self.orig_macros.get(i)
        return old is None or core.encode_macro(self.macros[i]) != core.encode_macro(old[0])

    def pick_button(self, i):
        if i is None or i < 0:
            return
        self.btitle.setText(core.BUTTON_LABELS[i])
        self.editor.load(self.entries[i])
        self.macro_info_update()
        warn = i == 0 and self.entries[0] != bytes(core.BUTTON_DEFAULT[0])
        self.statusBar().showMessage(T("Achtung: Die linke Taste ist nicht mehr Linksklick.") if warn else "")

    def edited(self):
        i = self.cur_btn()
        try:
            self.entries[i] = self.editor.value()
        except ValueError:
            return                      # incomplete input, reported when applying
        if self.entries[i][0] == 6 and i not in self.macros:
            self.macros[i] = core.Macro()
        self.macro_info_update()
        self.refresh_list()
        self.update_summary()

    def macro_info_update(self):
        i = self.cur_btn()
        m = self.macros.get(i)
        self.editor.macro_info.setText(
            T("{a} Schritte beim Drücken, {b} beim Loslassen").format(a=len(m.press), b=len(m.release)) if m else T("Noch leer."))

    def open_macro(self):
        i = self.cur_btn()
        dlg = MacroDialog(self.macros.get(i) or core.Macro(), self)
        if dlg.exec():
            self.macros[i] = dlg.result_macro()
            self.entries[i] = core.encode_button("macro")
            self.macro_info_update()
            self.refresh_list()
            self.update_summary()

    def button_default(self):
        i = self.cur_btn()
        self.entries[i] = bytes(core.BUTTON_DEFAULT[i])
        self.editor.load(self.entries[i])
        self.refresh_list()
        self.update_summary()

    # ---- collect changes
    def build(self):
        d = bytearray(self.orig)
        core.poll_set(d, self.poll.currentData())
        d[core.OFF_ANGLE] = 1 if self.angle.isChecked() else 0
        for i, sp in enumerate(self.dpi):
            core.dpi_set(d, i, sp.value(), sp.value())
        for i in range(core.N_BUTTONS):
            core.button_set(d, i, self.entries[i])
        return d

    def pending(self):
        d = self.build()
        n = len(core.diff_bytes(bytes(self.orig), bytes(d)))
        dirty = [i for i in self.macros if self.entries[i][0] == 6 and self.macro_dirty(i)]
        return d, n, dirty, self.name.text().strip() != self.orig_name

    def update_summary(self, *_):
        _, n, dirty, nm = self.pending()
        parts = []
        if n: parts.append(T("{n} Byte").format(n=n))
        if dirty: parts.append(T("{n} Makro(s)").format(n=len(dirty)))
        if nm: parts.append(T("Name"))
        self.changes.setText(T("Ungespeicherte Änderungen: ") + ", ".join(parts) if parts else "")

    # ---- apply
    def apply(self, full=False):
        """Writes the profile to the mouse. full: really write everything, not just changes."""
        if not self.loaded_ok and not self.demo:
            QMessageBox.warning(self, T("Fehler"), T("Das Profil wurde noch nicht von der Maus gelesen. Bitte „Neu laden“."))
            return
        try:
            self.editor.value()                                      # validate the input of the selected button
        except (ValueError, KeyError) as e:
            QMessageBox.warning(self, T("Eingabe prüfen"), f"{core.BUTTON_LABELS[self.cur_btn()]}: {e}")
            return
        d, n, dirty, name_changed = self.pending()
        if full:                                                     # also unchanged data, including name and macros
            dirty = [i for i in range(core.N_BUTTONS) if self.entries[i][0] == 6 and i in self.macros]
            name_changed, n = True, max(n, 1)
        if not (n or dirty or name_changed):
            self.statusBar().showMessage(T("Keine Änderungen."))
            return
        if d[core.OFF_BTN] != 1 or d[core.OFF_BTN + 1] != 1:
            if ask(self, T("Linke Taste"),
                   T("Die linke Taste ist nicht mehr Linksklick. Dann lässt sich die Maus "
                     "schwer bedienen. Trotzdem schreiben?")) != QMessageBox.StandardButton.Yes:
                return
        if len(self.name.text().strip().encode("utf-16-le")) > core.NAME_MAX_BYTES:
            QMessageBox.warning(self, T("Name zu lang"), T("Der Profilname darf höchstens 32 Zeichen haben."))
            return
        slot = self.slot_no()
        orig, new, new_name = bytes(self.orig), bytes(d), self.name.text().strip()
        macros = {i: core.encode_macro(self.macros[i]) for i in dirty}
        midx = self.macro_index
        # Only the changed 4-byte blocks (single bytes at the end) are checked and read back
        blocks = sorted({(i // 4) * 4 if i < 112 else i for i, _a, _b in core.diff_bytes(orig, new)})
        if full:
            blocks = list(range(0, 112, 4)) + [112, 113, 114]
        old_for_write = bytes(x ^ 0xFF for x in new) if full else orig   # "everything different" forces writing all parts
        span = lambda b: 4 if b < 112 else 1
        log.info("Schreibe Profil %d%s: %d Byte geändert, %d Block/Blöcke, %d Makro(s), Name: %s",
                 slot, " (komplett)" if full else "", len(core.diff_bytes(orig, new)), len(blocks), len(macros),
                 name_changed)

        def job():
            m = core.Mouse()
            try:
                bk = ""
                if blocks:
                    # Did anything change on the mouse at exactly these places? (e.g. by another program)
                    if not full and any(m.read(slot, b, span(b)) != orig[b:b + span(b)] for b in blocks):
                        raise core.DeviceError(T("Das Profil auf der Maus hat sich geändert. Bitte neu laden."))
                    bk = core.auto_backup("profile", slot, orig)
                for i, data in macros.items():
                    core.auto_backup("macro", midx(i), self.orig_macros.get(i, (None, b""))[1])
                    m.macro_write(midx(i), data)
                if blocks:
                    m.write_profile(slot, old_for_write, new)
                if name_changed:
                    m.write_name(slot, new_name)
                m.reload()
                if any(m.read(slot, b, span(b)) != new[b:b + span(b)] for b in blocks):
                    raise core.DeviceError(T("Rücklesen weicht ab. Backup: {bk}").format(bk=bk))
                return bk
            finally:
                m.close()

        def done(bk):
            # The written state was already verified by reading back: no full reload needed
            self.orig = bytearray(new)
            self.orig_name = new_name
            for i, raw in macros.items():
                self.orig_macros[i] = (self.macros[i], raw)
            self.names = {**getattr(self, "names", {}), slot: new_name}
            self.refresh_slot_texts()
            self.refresh_tray()
            self.refresh_list()
            self.update_summary()
            self.set_ui(True)
            self.statusBar().showMessage(T("Gespeichert."), 5000)
        self.run(job, done, T("Schreibe Profil {slot} …").format(slot=slot))

    def factory(self):
        if ask(self, T("Werkseinstellung"),
                                T("Profil {slot} im Editor auf Werkseinstellung setzen?\nGeschrieben wird erst mit „Auf Maus anwenden“.").format(slot=self.slot_no())) \
                != QMessageBox.StandardButton.Yes:
            return
        self.fill(bytearray(core.FACTORY_PROFILE), "Default", {}, None)
        self.update_summary()

    def set_active(self):
        self.activate_profile(self.slot_no())

    def activate_profile(self, slot, quiet=False):

        def job():
            m = core.Mouse()
            try:
                m.set_active(slot)
                return m.active()
            finally:
                m.close()
        self.run(job, lambda a: (None if quiet else self.set_ui(True), self.set_active_slot(a)),
                 T("Wechsle Profil …"), quiet=quiet,
                 fail=(lambda msg: log.warning("Automatischer Profilwechsel fehlgeschlagen: %s", msg)) if quiet else None)

    def set_active_slot(self, a):
        changed = bool(a) and a != getattr(self, "active_slot", None)
        self.active_slot = a
        if changed:
            n = getattr(self, "names", {}).get(a, "")
            self.notify(T("Profil {s} aktiv").format(s=a), n or T("Profil der Maus gewechselt"), kind="profile")
        self.refresh_slot_texts()
        self.refresh_tray()


PID_FILE = os.path.join(rlog.STATE_DIR, "instance.pid")


def _is_ratdws(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"ratdws_gui" in f.read()
    except OSError:
        return False


def take_over_instance(timeout=20.0):
    """Single instance: if one is already running it is quit cleanly (SIGTERM, then SIGKILL) and this one takes over."""
    import time
    os.makedirs(rlog.STATE_DIR, exist_ok=True)
    try:
        old = int(open(PID_FILE).read().strip())
    except (OSError, ValueError):
        old = 0
    if old and old != os.getpid() and _is_ratdws(old):
        try:
            os.kill(old, signal.SIGTERM)                          # the old instance quits cleanly by itself
            t0 = time.time()
            while _is_ratdws(old) and time.time() - t0 < timeout:
                time.sleep(0.1)
            if _is_ratdws(old):
                os.kill(old, signal.SIGKILL)
                time.sleep(0.3)
        except OSError:
            pass
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))

    def cleanup():
        try:
            if int(open(PID_FILE).read().strip()) == os.getpid():
                os.remove(PID_FILE)
        except (OSError, ValueError):
            pass
    atexit.register(cleanup)


_QT_LEVEL = {QtMsgType.QtDebugMsg: 10, QtMsgType.QtInfoMsg: 20, QtMsgType.QtWarningMsg: 30,
             QtMsgType.QtCriticalMsg: 40, QtMsgType.QtFatalMsg: 50}
_QT_NOISE = ("propagateSizeHints", "AdwaitaLegacy", "host portal", "Could not register app ID")


def qt_message_handler(mode, _ctx, msg):
    """Writes Qt messages (including last words before an abort) to the log and still prints them to stderr."""
    level = _QT_LEVEL.get(mode, 30)
    if level < 40 and any(n in msg for n in _QT_NOISE):
        level = 10
    log.log(level, "Qt: %s", msg)
    print(msg, file=sys.stderr)


def main():
    demo = sys.argv[sys.argv.index("--demo") + 1] if "--demo" in sys.argv else None
    if demo is None and "--screenshot" not in sys.argv:
        take_over_instance()                                      # before the log: the old instance is still cleaning up
    rlog.setup(debug=QSettings("ratdws", "ratdws").value("debug_log", False, type=bool))
    core.BACKUP_KEEP = max(3, QSettings("ratdws", "ratdws").value("backup_keep", core.BACKUP_KEEP, type=int))
    qInstallMessageHandler(qt_message_handler)
    app = QApplication(sys.argv)
    app.setApplicationName("ratdws")                              # otherwise Qt uses "ratdws_gui.py" (tray icon)
    app.setApplicationDisplayName("R.A.T. DWS")
    app.setDesktopFileName("ratdws")
    if demo is None and "--screenshot" not in sys.argv and not ask_disclaimer():
        sys.exit(0)                                               # not confirmed: send nothing to the mouse
    w = Window(demo)
    if not ("--minimized" in sys.argv and w.tray is not None and w.tray.isVisible()):
        w.show()
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))   # e.g. from a new instance
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    sig_timer = QTimer()                                          # keeps Python awake so the signal arrives
    sig_timer.timeout.connect(lambda: (log.info("Beendigung angefordert (Signal)"), w.quit_app()) if stop["flag"] else None)
    sig_timer.start(200)
    if "--screenshot" in sys.argv:           # for testing only
        out = sys.argv[sys.argv.index("--screenshot") + 1]
        tab = int(sys.argv[sys.argv.index("--tab") + 1]) if "--tab" in sys.argv else 0
        w.tabs.setCurrentIndex(tab)
        QTimer.singleShot(800, lambda: (w.grab().save(out), app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
