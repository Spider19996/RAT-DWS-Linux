"""Macro library: saved macros as JSON files in the folder ~/.local/share/ratdws/macros.

No dependency on Qt. Each file contains one macro:
{"name": ..., "repeat_while_held": ..., "press": [[kind, value], ...], "release": [[kind, value], ...]}
For tests the folder can be changed with the environment variable RATDWS_MACRO_DIR.
"""
import json, os, re

import ratdws_core as core
from ratdws_i18n import T

MACRO_DIR = os.environ.get("RATDWS_MACRO_DIR") or os.path.expanduser("~/.local/share/ratdws/macros")
NAME_MAX = 21                                    # name length the mouse stores in the macro
STEP_KINDS = {"delay", "key_down", "key_up", "mouse_down", "mouse_up", "wheel", "consumer"}


def macro_to_dict(m):
    return {"name": m.name, "repeat_while_held": m.repeat_while_held,
            "press": [list(s) for s in m.press], "release": [list(s) for s in m.release]}


def macro_from_dict(d):
    """Raises ValueError (or KeyError/TypeError for broken files) if something is wrong."""
    def steps(lst):
        out = []
        for k, v in lst:
            if k not in STEP_KINDS or not isinstance(v, int) or isinstance(v, bool):
                raise ValueError(T("Ungültiger Schritt in der Datei: {s}").format(s=(k, v)))
            out.append((k, v))
        return out
    m = core.Macro(str(d.get("name", ""))[:NAME_MAX], steps(d.get("press", [])), steps(d.get("release", [])),
                   bool(d.get("repeat_while_held", False)))
    core.encode_macro(m)                         # validates all values (key codes etc.)
    return m


def size(m):
    """Space the macro takes up on the mouse (bytes)."""
    return len(core.encode_macro(m))


def _slug(name):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name.strip()).strip(". ")
    return (s or "Makro")[:60]


def path_for(name):
    """File path for a macro with this name (without checking for collisions)."""
    return os.path.join(MACRO_DIR, _slug(name) + ".json")


def unique_path(name, ignore=None):
    base = _slug(name)
    p, n = os.path.join(MACRO_DIR, base + ".json"), 2
    while os.path.exists(p) and p != ignore:
        p = os.path.join(MACRO_DIR, f"{base} ({n}).json")
        n += 1
    return p


def save(m, path=None):
    """Saves the macro. Without a path a new file is created (existing ones are not overwritten)."""
    os.makedirs(MACRO_DIR, exist_ok=True)
    path = path or unique_path(m.name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(macro_to_dict(m), f, ensure_ascii=False, indent=1)
    return path


def load(path):
    with open(path, encoding="utf-8") as f:
        return macro_from_dict(json.load(f))


def entries():
    """[(path, macro)] of all valid files, sorted by name. Broken files are skipped."""
    out = []
    try:
        names = os.listdir(MACRO_DIR)
    except OSError:
        return out
    for fn in names:
        if fn.lower().endswith(".json"):
            p = os.path.join(MACRO_DIR, fn)
            try:
                out.append((p, load(p)))
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return sorted(out, key=lambda e: (e[1].name or os.path.basename(e[0])).casefold())


def delete(path):
    os.remove(path)


def rename(path, new_name):
    """Renames the macro (name in the macro and file name). Returns the new path."""
    m = load(path)
    m.name = new_name.strip()[:NAME_MAX]
    new = unique_path(m.name, ignore=path)
    save(m, new)
    if new != path:
        os.remove(path)
    return new


def duplicate(path):
    m = load(path)
    suffix = T(" (Kopie)")
    m.name = (m.name[:NAME_MAX - len(suffix)] + suffix)
    return save(m)


def import_file(src):
    """Copies a macro from any JSON file into the library."""
    with open(src, encoding="utf-8") as f:
        m = macro_from_dict(json.load(f))
    return save(m)


def export_file(path, dest):
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(macro_to_dict(load(path)), f, ensure_ascii=False, indent=1)
