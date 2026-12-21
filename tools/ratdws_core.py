"""Core module for the Mad Catz R.A.T. DWS (USB 0738:0c09): protocol, functions, macros.

All formats are described in docs/PROTOCOL.md.
No dependency on Qt. Used by ratdws.py (command line) and ratdws_gui.py.
"""
import datetime, fcntl, glob, os, re, select, time
from dataclasses import dataclass, field

from ratdws_i18n import T, LANG
from ratdws_log import log

VERSION = "0.10.1"
USB_ID = "0738:0c09"

REPORT_ID, LEN = 0x0C, 9
DATA_LEN = 115
SLOTS = (1, 2, 3, 4)
NAME_START, NAME_LEN = 191, 65
NAME_MAX_BYTES = 64                                # 32 characters in UTF-16
OFF_ROTAX, OFF_LIFT, OFF_ANGLE, OFF_DPI, OFF_BTN, OFF_POLL = 0, 1, 2, 4, 28, 114
DPI_LEVELS = 4
N_BUTTONS = 14
POLL = {1000: 1, 500: 2, 250: 4, 125: 8}

# button names (tilt left/right are crossed in the mouse, see docs/PROTOCOL.md)
BUTTONS = ["links", "rechts", "mitte", "zurueck", "vor", "precision", "dpi",
           "profil", "kippen-r", "kippen-l", "rad-hoch", "rad-runter", "daumen-l", "daumen-r"]
BUTTON_LABELS = [T("Linke Taste"), T("Rechte Taste"), T("Mausrad-Klick"), T("Zurück"), T("Vor"),
                 T("Präzisions-Taste"), T("DPI-Taste"), T("Profil-Taste"), T("Mausrad kippen rechts"),
                 T("Mausrad kippen links"), T("Mausrad hoch"), T("Mausrad runter"), T("Daumenrad links"),
                 T("Daumenrad rechts")]

# factory defaults of the buttons
BUTTON_DEFAULT = [
    (1, 1, 0, 0, 0, 0), (1, 2, 0, 0, 0, 0), (1, 4, 0, 0, 0, 0), (1, 8, 0, 0, 0, 0),
    (1, 16, 0, 0, 0, 0), (16, 3, 0, 3, 0, 0), (11, 0, 0, 0, 0, 0), (24, 0, 0, 0, 0, 0),
    (7, 0, 0, 0, 0, 0), (8, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0), (0, 1, 0, 0, 0, 0),
    (0, 0, 1, 0, 0, 0), (0, 1, 1, 0, 0, 0)]

# factory defaults of a profile (as read from the mouse, slots 1-4 identical)
FACTORY_PROFILE = bytes.fromhex(
    "08020041" "07000700" "0f000f00" "3f003f00" "9f009f00" "f1ff0000" "f6ff0000"
    "010100000000" "010200000000" "010400000000" "010800000000" "011000000000"
    "100300030000" "0b0000000000" "180000000000" "070000000000" "080000000000"
    "000000000000" "000100000000" "000001000000" "000101000000"
    "00" "0a" "88")
assert len(FACTORY_PROFILE) == DATA_LEN

# ---------------------------------------------------------------- key names (HID)
MODIFIERS = {"ctrl": 0x01, "shift": 0x02, "alt": 0x04, "gui": 0x08, "super": 0x08,
             "rctrl": 0x10, "rshift": 0x20, "ralt": 0x40, "rgui": 0x80}
KEYS = {c: 4 + i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")}
KEYS.update({c: 30 + i for i, c in enumerate("1234567890")})
KEYS.update({"enter": 40, "esc": 41, "backspace": 42, "tab": 43, "space": 44, "minus": 45,
             "equal": 46, "delete": 76, "insert": 73, "home": 74, "end": 77, "pageup": 75,
             "pagedown": 78, "right": 79, "left": 80, "down": 81, "up": 82, "capslock": 57,
             "printscreen": 70, "pause": 72, "menu": 101})
KEYS.update({f"f{i}": 57 + i for i in range(1, 13)})
KEYS.update({f"f{i}": 91 + i for i in range(13, 25)})            # F13..F24 = HID 104..115
KEYS.update({"scrolllock": 71, "numlock": 83, "kpdiv": 84, "kpmul": 85, "kpminus": 86, "kpplus": 87,
             "kpenter": 88, "kpdot": 99, "kp0": 98})
KEYS.update({f"kp{i}": 88 + i for i in range(1, 10)})             # Num 1..9 = HID 89..97
KEY_NAME = {v: k for k, v in KEYS.items()}

CONSUMER = [("Play/Pause", 0xCD), (T("Nächster Titel"), 0xB5), (T("Vorheriger Titel"), 0xB6),
            (T("Stopp"), 0xB7), (T("Lauter"), 0xE9), (T("Leiser"), 0xEA), (T("Stumm"), 0xE2),
            (T("Browser-Startseite"), 0x223), (T("Rechner"), 0x192), (T("E-Mail"), 0x18A)]

MOUSE_BTNS = [(T("Links"), 1), (T("Rechts"), 2), (T("Mitte"), 4), (T("Zurück"), 8), (T("Vor"), 16)]
WHEEL_DIRS = [T("Mausrad hoch"), T("Mausrad runter"), T("Daumenrad links"), T("Daumenrad rechts")]


# alternative spellings for input (German, English, short forms) -> internal name
ALIASES = {"strg": "ctrl", "steuerung": "ctrl", "control": "ctrl", "umschalt": "shift", "umsch": "shift",
           "win": "gui", "windows": "gui", "meta": "gui", "cmd": "gui", "altgr": "ralt",
           "strgrechts": "rctrl", "umschaltrechts": "rshift", "winrechts": "rgui", "rightctrl": "rctrl",
           "rightshift": "rshift", "rightalt": "ralt", "rightwin": "rgui",
           "eingabe": "enter", "return": "enter", "escape": "esc", "leertaste": "space", "leer": "space",
           "rücktaste": "backspace", "rueck": "backspace", "entf": "delete", "entfernen": "delete",
           "del": "delete", "einfg": "insert", "ins": "insert", "pos1": "home", "bildauf": "pageup",
           "bildab": "pagedown", "pgup": "pageup", "pgdn": "pagedown", "pfeilhoch": "up",
           "pfeilrunter": "down", "pfeillinks": "left", "pfeilrechts": "right", "hoch": "up",
           "runter": "down", "links": "left", "rechts": "right", "tabulator": "tab", "druck": "printscreen"}

# display names (for display only; input understands both)
_DISPLAY = {
    "de": {"ctrl": "Strg", "shift": "Umschalt", "alt": "Alt", "gui": "Win", "rctrl": "Strg rechts",
           "rshift": "Umschalt rechts", "ralt": "AltGr", "rgui": "Win rechts", "enter": "Eingabe",
           "space": "Leertaste", "backspace": "Rücktaste", "delete": "Entf", "insert": "Einfg",
           "home": "Pos1", "end": "Ende", "pageup": "Bild auf", "pagedown": "Bild ab", "esc": "Esc",
           "tab": "Tab", "up": "Pfeil hoch", "down": "Pfeil runter", "left": "Pfeil links",
           "right": "Pfeil rechts", "pause": "Pause", "printscreen": "Druck", "menu": "Menü", "capslock": "Feststell",
           "scrolllock": "Rollen", "numlock": "Num-Lock"},
    "en": {"ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "gui": "Win", "rctrl": "Right Ctrl",
           "rshift": "Right Shift", "ralt": "AltGr", "rgui": "Right Win", "enter": "Enter",
           "space": "Space", "backspace": "Backspace", "delete": "Delete", "insert": "Insert",
           "home": "Home", "end": "End", "pageup": "Page up", "pagedown": "Page down", "esc": "Esc",
           "tab": "Tab", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
           "pause": "Pause", "printscreen": "Print", "menu": "Menu", "capslock": "Caps Lock",
           "scrolllock": "Scroll Lock", "numlock": "Num Lock"}}


def display_key(name):
    """Display name of a key in the selected language ('ctrl' -> 'Strg', 'a' -> 'A')."""
    n = _DISPLAY.get(LANG, _DISPLAY["en"]).get(name)
    if not n and name.startswith("kp"):
        rest = {"div": "/", "mul": "*", "minus": "−", "plus": "+", "enter": "Enter", "dot": ","}.get(name[2:], name[2:])
        n = "Num " + rest
    return n or (name.upper() if len(name) == 1 or (name[0] == "f" and name[1:].isdigit()) else name)


def keys_display(mods, usages):
    """Like keys_to_text, but for display: 'Strg+Umschalt+A'."""
    names = [n for n, b in (("ctrl", 1), ("shift", 2), ("alt", 4), ("gui", 8),
                            ("rctrl", 16), ("rshift", 32), ("ralt", 64), ("rgui", 128)) if mods & b]
    return "+".join(display_key(n) for n in names + [KEY_NAME.get(u, f"usage{u}") for u in usages if u])


def keys_to_text(mods, usages):
    names = [n for n, b in (("ctrl", 1), ("shift", 2), ("alt", 4), ("gui", 8),
                            ("rctrl", 16), ("rshift", 32), ("ralt", 64), ("rgui", 128)) if mods & b]
    return "+".join(names + [KEY_NAME.get(u, f"usage{u}") for u in usages if u])


def text_to_keys(text):
    """'ctrl+shift+a' -> (modifier, [usages]). Raises ValueError."""
    mods, keys = 0, []
    for part in text.lower().replace(" ", "").split("+"):
        if not part:
            continue
        part = ALIASES.get(part, part)
        if part in MODIFIERS:
            mods |= MODIFIERS[part]
        elif part in KEYS:
            keys.append(KEYS[part])
        elif part.startswith("usage") and part[5:].isdigit():
            keys.append(int(part[5:]))
        else:
            raise ValueError(T("Unbekannte Taste: {part!r}").format(part=part))
    if len(keys) > 3:
        raise ValueError(T("Maximal 3 Tasten plus Modifier."))
    if not keys and not mods:
        raise ValueError(T("Keine Taste angegeben."))
    return mods, keys


# ---------------------------------------------------------------- button functions
# key, code, display name, group
FUNCTIONS = [
    ("mouse", 1, T("Maustaste"), T("Maus")),
    ("wheel", 0, T("Mausrad-Richtung"), T("Maus")),
    ("keys", 2, T("Tastenkombination"), T("Tastatur")),
    ("consumer", 3, T("Medientaste"), T("Tastatur")),
    ("macro", 6, T("Makro"), T("Makro")),
    ("precision", 16, T("Precision Aim (Zielmodus)"), "DPI"),
    ("dpi_up", 9, T("DPI erhöhen"), "DPI"),
    ("dpi_down", 10, T("DPI verringern"), "DPI"),
    ("dpi_cycle_up", 11, T("DPI durchschalten"), "DPI"),
    ("profile_next", 24, T("Profil wechseln"), T("Profil")),
    ("tilt_right", 7, T("Kippen rechts"), T("Sonstiges")),
    ("tilt_left", 8, T("Kippen links"), T("Sonstiges")),
    ("off", 0xFF, T("Deaktiviert"), T("Sonstiges")),
]
F_BY_KEY = {f[0]: f for f in FUNCTIONS}
F_BY_CODE = {f[1]: f for f in FUNCTIONS}


def dpi_to_raw(v):
    return (v - 100) // 100


def raw_to_dpi(v):
    return (v + 1) * 100


def decode_button(e):
    """6 bytes -> (function key, params dict). Unknown -> ('raw', {'raw': bytes})."""
    e = bytes(e)
    c = e[0]
    f = F_BY_CODE.get(c)
    if f is None:
        return "raw", {"raw": e}
    k = f[0]
    if k == "mouse":
        return k, {"button": e[1]}
    if k == "wheel":
        return k, {"dir": (e[2] << 1) + e[1]}
    if k == "keys":
        return k, {"mods": e[1], "usages": [u for u in e[2:5] if u]}
    if k == "consumer":
        return k, {"usage": e[1] | e[2] << 8}
    if k == "precision":
        return k, {"y": raw_to_dpi(e[1] | e[2] << 8), "x": raw_to_dpi(e[3] | e[4] << 8)}
    return k, {}


def encode_button(k, p=None):
    p = p or {}
    if k == "raw":
        return bytes(p["raw"])
    code = F_BY_KEY[k][1]
    b = bytearray(6)
    b[0] = code
    if k == "mouse":
        b[1] = p["button"]
    elif k == "wheel":
        b[1], b[2] = p["dir"] & 1, p["dir"] >> 1
    elif k == "keys":
        b[1] = p["mods"]
        for i, u in enumerate(p["usages"][:3]):
            b[2 + i] = u
    elif k == "consumer":
        b[1], b[2] = p["usage"] & 0xFF, p["usage"] >> 8
    elif k == "precision":
        y, x = dpi_to_raw(p["y"]), dpi_to_raw(p["x"])
        b[1:5] = bytes([y & 0xFF, y >> 8, x & 0xFF, x >> 8])
    return bytes(b)


def describe_button(e):
    k, p = decode_button(e)
    if k == "raw":
        return T("Unbekannt (Code 0x{c:02x})").format(c=e[0])
    label = F_BY_KEY[k][2]
    if k == "mouse":
        return T("Maus: ") + next((n for n, v in MOUSE_BTNS if v == p["button"]), f"0x{p['button']:02x}")
    if k == "wheel":
        return WHEEL_DIRS[p["dir"]] if p["dir"] < 4 else T("Rad {d}").format(d=p["dir"])
    if k == "keys":
        return T("Taste: ") + keys_display(p["mods"], p["usages"])
    if k == "consumer":
        return T("Medien: ") + next((n for n, v in CONSUMER if v == p["usage"]), f"0x{p['usage']:04x}")
    if k == "precision":
        return f"Precision Aim ({p['x']}x{p['y']} DPI)"
    return label


# ---------------------------------------------------------------- macros
@dataclass
class Macro:
    name: str = ""
    press: list = field(default_factory=list)      # steps on press
    release: list = field(default_factory=list)    # steps on release
    repeat_while_held: bool = False                # repeat while the button is held


# steps: ("delay", ms) ("key_down", usage) ("key_up", usage) ("mouse_down", 1..5)
#        ("mouse_up", 1..5) ("wheel", +1/-1) ("consumer", usage)
MACRO_ENTER, MACRO_HOLD, MACRO_EXIT = 5, 7, 1
MACRO_NAME_BYTES = 42
MACRO_PAGE = 256


def _encode_steps(steps):
    out = bytearray()
    for kind, v in steps:
        if kind == "delay":
            ticks = min(0xFFFF, int((v + 7) / 7.5))
            out += bytes([1, ticks & 0xFF, ticks >> 8])
        elif kind in ("key_down", "key_up"):
            down = kind == "key_down"
            if 224 <= v <= 231:
                out.append((0x70 if down else 0xF0) + v - 224)
            elif 4 <= v <= 110:
                out.append(v if down else v | 0x80)
            else:
                raise ValueError(T("Tastencode {v} nicht erlaubt").format(v=v))
        elif kind in ("mouse_down", "mouse_up"):
            if not 1 <= v <= 5:
                raise ValueError(T("Maustaste 1..5"))
            out.append((0x78 if kind == "mouse_down" else 0xF8) + v - 1)
        elif kind == "wheel":
            out.append(0xFE if v > 0 else 0x7E)
        elif kind == "consumer":
            out += bytes([3, v & 0xFF, v >> 8, 0, 3, 0, 0, 0])
        else:
            raise ValueError(T("Unbekannter Schritt {kind}").format(kind=kind))
    return bytes(out)


def _decode_steps(b):
    steps, i = [], 0
    while i < len(b):
        c = b[i]
        if c == 1 and i + 2 < len(b):
            steps.append(("delay", round((b[i + 1] | b[i + 2] << 8) * 7.5)))
            i += 3
        elif c == 3 and i + 7 < len(b):
            steps.append(("consumer", b[i + 1] | b[i + 2] << 8))
            i += 8
        elif 0x70 <= c <= 0x77:
            steps.append(("key_down", c - 0x70 + 224)); i += 1
        elif 0xF0 <= c <= 0xF7:
            steps.append(("key_up", c - 0xF0 + 224)); i += 1
        elif 0x78 <= c <= 0x7C:
            steps.append(("mouse_down", c - 0x78 + 1)); i += 1
        elif 0xF8 <= c <= 0xFC:
            steps.append(("mouse_up", c - 0xF8 + 1)); i += 1
        elif c == 0xFE:
            steps.append(("wheel", 1)); i += 1
        elif c == 0x7E:
            steps.append(("wheel", -1)); i += 1
        elif 4 <= c <= 110:
            steps.append(("key_down", c)); i += 1
        elif 0x84 <= c <= 0xEE:
            steps.append(("key_up", c & 0x7F)); i += 1
        else:
            raise ValueError(T("Unbekanntes Makro-Byte 0x{c:02x} bei {i}").format(c=c, i=i))
    return steps


def macro_from_text(text, delay_ms=0, name=""):
    """Converts text into macro steps (press/release keys, capital letters with Shift).
    Allowed: letters a-z, digits, space, newline, tab. Other characters depend on the
    keyboard layout of the computer and are rejected."""
    steps = []
    for ch in text:
        low = ch.lower()
        if ch == " ":
            usage, shift = KEYS["space"], False
        elif ch == "\n":
            usage, shift = KEYS["enter"], False
        elif ch == "\t":
            usage, shift = KEYS["tab"], False
        elif low in KEYS and (low.isalnum() and len(low) == 1):
            usage, shift = KEYS[low], ch.isupper()
        else:
            raise ValueError(T("Zeichen {ch!r} wird nicht unterstützt (nur a-z, 0-9, Leerzeichen, Enter, Tab).").format(ch=ch))
        if shift:
            steps.append(("key_down", 225))              # left shift key
        steps += [("key_down", usage), ("key_up", usage)]
        if shift:
            steps.append(("key_up", 225))
        if delay_ms:
            steps.append(("delay", delay_ms))
    return Macro(name or text[:21], steps, [])


def encode_macro(m):
    name = m.name.encode("utf-16-le")[:MACRO_NAME_BYTES]
    namefield = name.ljust(MACRO_NAME_BYTES, b"\0")
    out = bytearray()
    for code, steps in ((MACRO_HOLD if m.repeat_while_held else MACRO_ENTER, m.press),
                        (MACRO_EXIT, m.release)):
        if not steps:
            continue
        body = _encode_steps(steps)
        out += bytes([code, 0, 1, len(body) & 0xFF, len(body) >> 8, len(name)])
        out += namefield + body
    return bytes(out)


def decode_macro(data):
    """Returns (Macro, complete). 'complete' is False if the data looks truncated."""
    m, pos = Macro(), 0
    while pos + 6 + MACRO_NAME_BYTES <= len(data) and data[pos] != 0xFF:
        code, _, _, lo, hi, nlen = data[pos:pos + 6]
        n = lo | hi << 8
        start = pos + 6 + MACRO_NAME_BYTES
        if start + n > len(data):
            return m, False
        if code in (MACRO_ENTER, MACRO_HOLD, MACRO_EXIT):
            steps = _decode_steps(data[start:start + n])
            if code == MACRO_EXIT:
                m.release = steps
            else:
                m.press = steps
                m.repeat_while_held = code == MACRO_HOLD
            m.name = data[pos + 6:pos + 6 + min(nlen, MACRO_NAME_BYTES)].decode("utf-16-le", "replace")
        pos = start + n
    return m, True


# ---------------------------------------------------------------- device access
def _ioc(nr, size):
    return (3 << 30) | (size << 16) | (ord("H") << 8) | nr


SYSFS = os.environ.get("RATDWS_SYSFS") or "/sys/class/hidraw"      # replaceable for tests
_selected = None                                                    # selected mouse (port id)
DELAY_SET = float(os.environ.get("RATDWS_DELAY_SET", 0.04))      # wait after sending
DELAY_POLL = float(os.environ.get("RATDWS_DELAY_POLL", 0.04))    # pause between answer polls
_last_ok = 0.0                                                      # time of the last successful answer


def _uevent(text):
    return dict(ln.split("=", 1) for ln in text.splitlines() if "=" in ln)


def find_devices():
    """All connected R.A.T. DWS: [{'path', 'phys', 'uniq', 'port', 'label'}]. 'phys' is the
    port id (stays the same as long as the mouse stays in the same USB port)."""
    out = []
    for d in sorted(glob.glob(SYSFS + "/hidraw*")):
        try:
            uevent = open(d + "/device/uevent").read()
            desc = open(d + "/device/report_descriptor", "rb").read()
        except OSError:
            continue
        if "00000738:00000C09" in uevent.upper() and bytes.fromhex("850c9508b101") in desc:
            ev = _uevent(uevent)
            base = ev.get("HID_PHYS", "").rsplit("/", 1)[0] or os.path.basename(d)
            port = base.rsplit("-", 1)[-1]
            uniq = ev.get("HID_UNIQ", "")
            try:                                                      # USB serial number, if the mouse reports one
                serial = open(d + "/device/../../serial").read().strip()
            except OSError:
                serial = ""
            uniq = uniq or serial
            label = T("R.A.T. DWS (USB {port})").format(port=port) + (f" – {uniq}" if uniq else "")
            out.append({"path": "/dev/" + os.path.basename(d), "phys": base, "uniq": uniq,
                        "port": port, "label": label})
    return out


def set_selected(phys):
    """Selects the mouse to work with (None = the first one found)."""
    global _selected
    _selected = phys or None
    log.info("Gewählte Maus: %s", _selected or "automatisch")


def selected():
    return _selected


def device_tag():
    """Short id of the selected mouse for backup file names ('' if none selected)."""
    return re.sub(r"[^A-Za-z0-9]+", "_", _selected).strip("_")[-24:] if _selected else ""


def find_node():
    devs = find_devices()
    if _selected:
        return next((d["path"] for d in devs if d["phys"] == _selected), None)
    return devs[0]["path"] if devs else None


class DeviceError(Exception):
    pass


class Mouse:
    def __init__(self, path=None):
        path = path or find_node()
        if not path:
            raise DeviceError(T("Die gewählte Maus ist nicht angeschlossen.") if _selected
                              else T("Maus nicht gefunden (Konfigurations-Interface fehlt)."))
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError:
            raise DeviceError(T("Keine Berechtigung für {path} (udev-Regel installiert?)").format(path=path))
        self.path = path
        log.debug("Maus geöffnet: %s", path)

    def close(self):
        os.close(self.fd)

    def _set(self, data):
        buf = bytearray(LEN)
        buf[0] = REPORT_ID
        buf[1:1 + len(data)] = data
        fcntl.ioctl(self.fd, _ioc(0x06, LEN), buf)

    def _get(self):
        buf = bytearray(LEN)
        buf[0] = REPORT_ID
        fcntl.ioctl(self.fd, _ioc(0x07, LEN), buf)
        return bytes(buf)

    def cmd(self, data, expect=None, tries=None, accept=(0xB0,)):
        """Sends a command; the answer starts with 0xB0 and matches `expect`.
        The wireless mouse sleeps after a pause and only answers after a few tries: the wait between
        tries is therefore longer. After a pause there are up to 10 tries (about 15 s),
        while the mouse is awake only 4."""
        global _last_ok
        if tries is None:
            tries = 4 if time.monotonic() - _last_ok < 8 else 10
        for attempt in range(tries):
            if attempt:
                time.sleep(0.25 * attempt)
            try:
                self._set(data)
                time.sleep(DELAY_SET)
                for _ in range(10):
                    r = self._get()
                    if r[0] in accept and (expect is None or r[1:1 + len(expect)] == bytes(expect)):
                        log.debug("cmd %s -> %s (Versuch %d)", bytes(data).hex(" "), r.hex(" "), attempt + 1)
                        _last_ok = time.monotonic()
                        return r
                    time.sleep(DELAY_POLL)
            except OSError as e:                      # mouse currently not reachable
                log.debug("cmd %s: %s", bytes(data).hex(" "), e)
                time.sleep(0.2)
        log.warning("Keine passende Antwort auf %s", bytes(data).hex(" "))
        return None

    def need(self, data, expect, what):
        r = self.cmd(data, expect)
        if r is None:
            raise DeviceError(T("Keine Antwort der Maus: {what}. Die Funkmaus schläft oder ist aus: kurz bewegen und noch einmal versuchen.").format(what=what))
        return r

    # --- info
    def fw(self):
        a, b = self.cmd([0xC4, 0x08, 0x02]), self.cmd([0xC4, 0x08])
        return (a[3] if a else None), (b[3] if b else None)

    def active(self):
        r = self.cmd([0xDD, 0x10])
        return ((r[4] & 0x0F) + 1) if r else None

    def set_active(self, slot):
        self.need([0xDE, 0x10, 0x00, 0x40 + slot - 1], None, T("Profilwechsel"))

    # --- read/write profiles
    def read(self, slot, start, length):
        out, n = bytearray(), 0
        while n < length:
            idx = start + n
            if n < length - 3:
                r = self.need([0xDD, idx, slot], [0xC0, idx, slot], T("Lesen Slot {slot} @{idx}").format(slot=slot, idx=idx))
                out += r[4:8]; n += 4
            else:
                r = self.need([0xDF, idx, slot], [0xC0, idx, slot], T("Lesen Slot {slot} @{idx}").format(slot=slot, idx=idx))
                out.append(r[4]); n += 1
        return bytes(out)

    def profile(self, slot):
        return self.read(slot, 0, DATA_LEN)

    def name(self, slot):
        """Profile name. Reads only as many bytes as needed (length byte first)."""
        n = self.read(slot, NAME_START, 4)[0]
        if n in (0xFF, 0) or n > 64:
            return ""
        return self.read(slot, NAME_START, n + 1)[1:].decode("utf-16-le", "replace")

    def write_byte(self, slot, idx, val):
        self.need([0xDE, idx, slot, val], [0xC1, idx, slot], T("Schreiben Slot {slot} @{idx}").format(slot=slot, idx=idx))

    def write_dword(self, slot, idx, four):
        self.need([0xDC, idx, slot, *four], [0xC1, idx, slot], T("Schreiben Slot {slot} @{idx}").format(slot=slot, idx=idx))

    def write_changed(self, slot, old, new, base=0):
        """Only changed ranges; the rest at the end byte by byte (nothing is overwritten behind the data)."""
        i, n = 0, len(new)
        while i < n:
            if n - i >= 4:
                if old[i:i + 4] != new[i:i + 4]:
                    self.write_dword(slot, base + i, new[i:i + 4])
                i += 4
            else:
                if old[i] != new[i]:
                    self.write_byte(slot, base + i, new[i])
                i += 1

    def write_profile(self, slot, old, new):
        if new[59:63] != old[59:63]:      # precision-aim copy at offset 181..184
            self.write_dword(slot, 181, new[59:63])
        self.write_changed(slot, old, new)

    def write_name(self, slot, text):
        raw = text.encode("utf-16-le")
        if len(raw) > 64:
            raise ValueError(T("Name zu lang (max. 32 Zeichen)."))
        new = (bytes([len(raw)]) + raw).ljust(NAME_LEN, b"\0")
        self.write_changed(slot, self.read(slot, NAME_START, NAME_LEN), new, base=NAME_START)

    def reload(self):
        self.cmd([0xC4, 0x00])           # reload the profile data
        self.cmd([0xC4, 0x06, 0x02])     # mode switch after reloading

    # --- macros
    def macro_select(self, idx, write):
        self.need([0xC4, 0x0B, idx, 1 if write else 0], None, T("Makro wählen"))

    def _macro_addr(self, a):
        return [a & 0xFF, ((a >> 8) & 0xFF) | 0x80]

    def macro_read(self, idx, max_pages=4):
        self.macro_select(idx, False)
        data = bytearray()
        for page in range(max_pages):
            for a in range(page * MACRO_PAGE, (page + 1) * MACRO_PAGE, 4):
                lo, hi = self._macro_addr(a)
                r = self.need([0xDD, lo, hi], [0xC0, lo, hi], T("Makro lesen @{a}").format(a=a))   # reading answers with C0 (verified on the device)
                data += r[4:8]
                if a == 0 and data[0] == 0xFF:        # empty
                    return bytes(data)
            _, complete = decode_macro(bytes(data))
            if complete:
                break
        return bytes(data)

    def macro_write(self, idx, data):
        self.macro_select(idx, True)
        total = (len(data) + MACRO_PAGE - 1) // MACRO_PAGE * MACRO_PAGE or MACRO_PAGE
        padded = data.ljust(total, b"\xff")
        for a in range(0, total, 4):
            lo, hi = self._macro_addr(a)
            self.need([0xDC, lo, hi, *padded[a:a + 4]], [0xC1, lo, hi], T("Makro schreiben @{a}").format(a=a))

    # --- sensor
    def wait_event(self, timeout=0.5):
        """Input report 3 of the mouse (profile/DPI/calibration events). None on timeout."""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        try:
            return os.read(self.fd, 16)
        except BlockingIOError:
            return None


class EventListener:
    """Listens for messages from the mouse (profile and DPI changes, wireless status). Uses its own file
    handle so commands over another handle keep running undisturbed."""

    def __init__(self, path):
        try:
            self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except PermissionError:
            raise DeviceError(T("Keine Berechtigung für {path} (udev-Regel installiert?)").format(path=path))
        except OSError as e:
            raise DeviceError(str(e))

    def read(self, timeout=0.5):
        """Next message (bytes) or None. Raises DeviceError if the mouse is gone."""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        try:
            return os.read(self.fd, 64)
        except BlockingIOError:
            return None
        except OSError as e:
            raise DeviceError(str(e))

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


def parse_event(ev):
    """Message from the mouse -> {'type': ...} or None. Bytes: [3, kind, value, ...]."""
    if len(ev) < 3 or ev[0] != 3:
        return None
    kind, val = ev[1], ev[2]
    if kind == 0xA2:
        return {"type": "profile", "slot": val + 1}
    if kind == 0xA3 and len(ev) >= 5:
        return {"type": "dpi", "level": val + 1, "dpi": raw_to_dpi(ev[4] * 256 + ev[3])}   # same encoding as in the profile
    if kind == 0xAC and val in (0xD2, 0xD3):
        return {"type": "wireless", "connected": val == 0xD3}
    return None


# ---------------------------------------------------------------- profile helpers
def dpi_get(d, level):
    o = OFF_DPI + 4 * level
    return (raw_to_dpi(int.from_bytes(d[o + 2:o + 4], "little")),
            raw_to_dpi(int.from_bytes(d[o:o + 2], "little")))


def dpi_set(d, level, x, y):
    o = OFF_DPI + 4 * level
    d[o:o + 2] = dpi_to_raw(y).to_bytes(2, "little")
    d[o + 2:o + 4] = dpi_to_raw(x).to_bytes(2, "little")


def poll_get(d):
    return {v: k for k, v in POLL.items()}.get(d[OFF_POLL] & 0x0F, 0)


def poll_set(d, hz):
    d[OFF_POLL] = (d[OFF_POLL] & 0xF0) | 0x80 | POLL[hz]


def button_get(d, i):
    return bytes(d[OFF_BTN + 6 * i: OFF_BTN + 6 * i + 6])


def button_set(d, i, entry):
    d[OFF_BTN + 6 * i: OFF_BTN + 6 * i + 6] = entry


def diff_bytes(old, new):
    return [(i, old[i], new[i]) for i in range(len(new)) if old[i] != new[i]]


# ---------------------------------------------------------------- backups
BACKUP_KEEP = 10                                    # this many backup files are kept (newest)


def backup_dir():
    """Folder of the automatic backups: ~/.local/share/ratdws/backups (not in the project folder)."""
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    p = os.path.join(base, "ratdws", "backups")
    os.makedirs(p, exist_ok=True)
    return p


def _prune_backups():
    """Keeps the newest BACKUP_KEEP backups. The oldest one (original state) per profile/macro is
    always kept in addition and does not count."""
    try:
        d = backup_dir()
        files = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".bin")),
                       key=os.path.getmtime)
        groups = {}
        for f in files:                                       # group = file name without date and time
            groups.setdefault(os.path.basename(f).rsplit("-", 2)[0], []).append(f)
        for members in groups.values():                       # per group: keep the oldest, plus the newest ones
            rest = members[1:]
            for old in rest[:max(0, len(rest) - BACKUP_KEEP)]:
                os.remove(old)
    except OSError:
        pass


def save_file(path, data):
    with open(path, "wb") as f:
        f.write(data)
    if os.environ.get("SUDO_UID"):
        os.chown(path, int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))


def auto_backup(kind, number, data):
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = device_tag()
    path = os.path.join(backup_dir(), f"{kind}{number}-{tag + '-' if tag else ''}{stamp}.bin")
    save_file(path, data)
    _prune_backups()
    return path
