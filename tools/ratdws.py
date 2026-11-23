#!/usr/bin/env python3
"""ratdws – command line tool for the Mad Catz R.A.T. DWS (0738:0c09).

Read:    info | devices | show [SLOT] | backup
Change:  dpi SLOT LEVEL X [Y] | poll SLOT HZ | button SLOT BUTTON ACTION | name SLOT TEXT |
         reset SLOT | restore SLOT FILE | active SLOT

Write commands are a DRY RUN; nothing is written without --apply
(a backup goes to ~/.local/share/ratdws/backups/ first, the result is read back afterwards).

Actions for `button`:
  left right middle back forward       mouse button
  dpi-up dpi-down dpi-cycle            DPI functions
  profile  tilt-left tilt-right  off   switch profile / tilt / disabled
  precision:1600[,800]                 precision aim (X[,Y] in DPI)
  key:ctrl+shift+a                     key combination
  media:play|next|prev|stop|vol-up|vol-down|mute
  wheel:up|down|thumb-left|thumb-right wheel direction
  default                              factory default of the button
Macros are edited in the GUI (ratdws_gui.py).
"""
import argparse, os, sys
import ratdws_core as c

SIMPLE = {"left": ("mouse", {"button": 1}), "right": ("mouse", {"button": 2}),
          "middle": ("mouse", {"button": 4}), "back": ("mouse", {"button": 8}),
          "forward": ("mouse", {"button": 16}),
          "dpi-up": ("dpi_up", {}), "dpi-down": ("dpi_down", {}), "dpi-cycle": ("dpi_cycle_up", {}),
          "profile": ("profile_next", {}), "tilt-left": ("tilt_left", {}),
          "tilt-right": ("tilt_right", {}), "off": ("off", {})}
MEDIA = {"play": 0xCD, "next": 0xB5, "prev": 0xB6, "stop": 0xB7, "vol-up": 0xE9,
         "vol-down": 0xEA, "mute": 0xE2}
WHEEL = {"up": 0, "down": 1, "thumb-left": 2, "thumb-right": 3}


def die(msg):
    sys.exit("Error: " + msg)


def parse_action(text, idx):
    t = text.lower()
    if t == "default":
        return bytes(c.BUTTON_DEFAULT[idx])
    if t in SIMPLE:
        return c.encode_button(*SIMPLE[t])
    kind, _, arg = t.partition(":")
    try:
        if kind == "key":
            mods, keys = c.text_to_keys(arg)
            return c.encode_button("keys", {"mods": mods, "usages": keys})
        if kind == "media":
            return c.encode_button("consumer", {"usage": MEDIA[arg]})
        if kind == "wheel":
            return c.encode_button("wheel", {"dir": WHEEL[arg]})
        if kind == "precision":
            x, _, y = arg.partition(",")
            x, y = int(x), int(y or x)
            for v in (x, y):
                if not 100 <= v <= 16000 or v % 100:
                    die("DPI: 100..16000 in steps of 100")
            return c.encode_button("precision", {"x": x, "y": y})
    except (KeyError, ValueError) as e:
        die(f"Action {text!r}: {e}")
    die(f"Unknown action {text!r} (see --help)")


def show(d, name="", slot=None):
    print(f"=== Profile {slot or ''}: {name!r} ===")
    print(f"  Polling rate: {c.poll_get(d)} Hz")
    print(f"  Angle snap  : {'on' if d[c.OFF_ANGLE] else 'off'}")
    for i in range(c.DPI_LEVELS):
        x, y = c.dpi_get(d, i)
        print(f"  DPI level {i + 1}: {x}" + (f" x {y}" if x != y else ""))
    for i, n in enumerate(c.BUTTON_LABELS):
        print(f"  {n:17s}: {c.describe_button(c.button_get(d, i))}")


def commit(m, slot, new, apply):
    old = m.profile(slot)
    new = bytes(new)
    ch = c.diff_bytes(old, new)
    if not ch:
        print("No change needed."); return
    print(f"Changes to profile {slot} ({len(ch)} bytes):")
    for i, a, b in ch:
        print(f"  offset {i:3d}: {a:02x} -> {b:02x}")
    if not apply:
        print("\nDRY RUN – nothing written (use --apply to write)."); return
    bk = c.auto_backup("profile", slot, old)
    print("Backup:", os.path.relpath(bk))
    m.write_profile(slot, old, new)
    m.reload()
    if m.profile(slot) == new:
        print("OK – written and confirmed by reading back.")
    else:
        print(f"WARNING: read-back differs. Undo with: restore {slot} {os.path.relpath(bk)} --apply")
        sys.exit(1)


def slot_of(s):
    if not s.isdigit() or int(s) not in c.SLOTS:
        die("Profile must be 1..4")
    return int(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--device")
    ap.add_argument("--mouse", type=int, help="with several mice: number from `devices`")
    sub = ap.add_subparsers(dest="c", required=True)
    sub.add_parser("info")
    sub.add_parser("devices")
    p = sub.add_parser("show"); p.add_argument("slot", nargs="?"); p.add_argument("--file")
    sub.add_parser("backup")
    p = sub.add_parser("restore"); p.add_argument("slot"); p.add_argument("file")
    p = sub.add_parser("reset"); p.add_argument("slot")
    p = sub.add_parser("dpi"); p.add_argument("slot"); p.add_argument("level", type=int)
    p.add_argument("x", type=int); p.add_argument("y", type=int, nargs="?")
    p = sub.add_parser("poll"); p.add_argument("slot"); p.add_argument("hz", type=int)
    p = sub.add_parser("button"); p.add_argument("slot"); p.add_argument("name"); p.add_argument("action")
    p = sub.add_parser("name"); p.add_argument("slot"); p.add_argument("text")
    p = sub.add_parser("active"); p.add_argument("slot")
    a = ap.parse_args()

    if a.c == "show" and a.file:
        show(bytearray(open(a.file, "rb").read())); return
    if a.c == "devices":
        devs = c.find_devices()
        for n, d in enumerate(devs, 1):
            print(f"{n}: {d['label']}  [{d['path']}]")
        if not devs:
            print("No mouse found.")
        return
    if a.mouse:
        devs = c.find_devices()
        if not 1 <= a.mouse <= len(devs):
            die(f"--mouse: {len(devs)} mouse/mice found")
        c.set_selected(devs[a.mouse - 1]["phys"])
    try:
        m = c.Mouse(a.device)
        run(m, a)
    except c.DeviceError as e:
        die(str(e))


def run(m, a):
    if a.c == "info":
        mf, df = m.fw()
        h = lambda v: f"0x{v:02x}" if v is not None else "no answer"
        print(f"Device: {m.path}\nFirmware mouse: {h(mf)}  dongle: {h(df)}\nActive profile: {m.active() or 'no answer'}")
    elif a.c == "show":
        for s in ([slot_of(a.slot)] if a.slot else c.SLOTS):
            show(bytearray(m.profile(s)), m.name(s), s)
    elif a.c == "backup":
        for s in c.SLOTS:
            print("saved:", os.path.relpath(c.auto_backup("profile", s, m.profile(s))))
    elif a.c == "active":
        s = slot_of(a.slot)
        if a.apply:
            m.set_active(s); print("Active profile:", m.active())
        else:
            print(f"DRY RUN: would activate profile {s} (--apply)")
    else:
        s = slot_of(a.slot)
        d = bytearray(m.profile(s))
        if a.c == "restore":
            data = open(a.file, "rb").read()
            if len(data) != c.DATA_LEN:
                die(f"File must be {c.DATA_LEN} bytes")
            commit(m, s, data, a.apply)
        elif a.c == "reset":
            commit(m, s, c.FACTORY_PROFILE, a.apply)
        elif a.c == "dpi":
            if not 1 <= a.level <= c.DPI_LEVELS:
                die("Level 1..4")
            y = a.y or a.x
            for v in (a.x, y):
                if not 100 <= v <= 16000 or v % 100:
                    die("DPI: 100..16000 in steps of 100")
            c.dpi_set(d, a.level - 1, a.x, y)
            commit(m, s, d, a.apply)
        elif a.c == "poll":
            if a.hz not in c.POLL:
                die("125, 250, 500 or 1000")
            c.poll_set(d, a.hz)
            commit(m, s, d, a.apply)
        elif a.c == "button":
            if a.name not in c.BUTTONS:
                die("Unknown button: " + ", ".join(c.BUTTONS))
            i = c.BUTTONS.index(a.name)
            c.button_set(d, i, parse_action(a.action, i))
            commit(m, s, d, a.apply)
        elif a.c == "name":
            print(f"New name for profile {s}: {a.text!r}")
            if len(a.text.encode("utf-16-le")) > c.NAME_MAX_BYTES:
                die("Name too long (max. 32 characters)")
            if a.apply:
                m.write_name(s, a.text); m.reload(); print("Name now:", repr(m.name(s)))
            else:
                print("DRY RUN (--apply)")


if __name__ == "__main__":
    main()
