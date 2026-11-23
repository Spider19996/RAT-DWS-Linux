"""Backup and restore of profiles (no Qt).

File format (JSON): {"format": "ratdws-backup", "version": 1, "created": ..., "firmware": {...},
  "profiles": {"1": {"name": ..., "data": <115 bytes as hex>, "macros": {"<button>": <hex>}}, ...}}
Macros are stored per button (0..13) so a profile can also be loaded into another slot.
"""
import datetime, json

import ratdws_core as core
from ratdws_i18n import T
from ratdws_log import log

FORMAT = "ratdws-backup"
VERSION = 1


def _macro_idx(slot, button):
    return button + (slot - 1) * core.N_BUTTONS


def export_slot(m, slot):
    """Reads profile, name and the macros used by the profile from the mouse."""
    data = m.profile(slot)
    macros = {}
    for i in range(core.N_BUTTONS):
        if core.button_get(data, i)[0] == 6:
            macros[str(i)] = m.macro_read(_macro_idx(slot, i)).hex()
    return {"name": m.name(slot), "data": data.hex(), "macros": macros}


def export_slots(m, slots=core.SLOTS):
    fw = m.fw()
    return {"format": FORMAT, "version": VERSION,
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "firmware": {"mouse": fw[0], "dongle": fw[1]},
            "profiles": {str(s): export_slot(m, s) for s in slots}}


def validate(d):
    """Validates a loaded backup. Raises ValueError with an understandable message."""
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ValueError(T("Das ist keine Sicherungsdatei dieses Programms."))
    if d.get("version") != VERSION:
        raise ValueError(T("Unbekannte Version der Sicherungsdatei: {v}").format(v=d.get("version")))
    profs = d.get("profiles")
    if not isinstance(profs, dict) or not profs:
        raise ValueError(T("Die Sicherungsdatei enthält keine Profile."))
    for key, e in profs.items():
        if not (key.isdigit() and int(key) in core.SLOTS):
            raise ValueError(T("Ungültiger Profilplatz in der Datei: {k}").format(k=key))
        try:
            data = bytes.fromhex(e["data"])
            name = str(e.get("name", ""))
            macros = {int(b): bytes.fromhex(h) for b, h in e.get("macros", {}).items()}
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ValueError(T("Profil {k} in der Datei ist beschädigt.").format(k=key))
        if len(data) != core.DATA_LEN:
            raise ValueError(T("Profil {k}: falsche Datenlänge.").format(k=key))
        if len(name.encode("utf-16-le")) > core.NAME_MAX_BYTES:
            raise ValueError(T("Profil {k}: Name zu lang.").format(k=key))
        for b, raw in macros.items():
            if not 0 <= b < core.N_BUTTONS or len(raw) % 4 or len(raw) > 4096:
                raise ValueError(T("Profil {k}: ungültiges Makro.").format(k=key))
    return d


def load_file(path):
    with open(path, encoding="utf-8") as f:
        return validate(json.load(f))


def save_file(path, d):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def restore_slot(m, entry, slot):
    """Writes an entry into profile `slot`. Backs up the profile and the overwritten macros first;
    reads back afterwards. Raises core.DeviceError if the result does not match."""
    new = bytes.fromhex(entry["data"])
    old = m.profile(slot)
    core.auto_backup("profile", slot, old)
    for b, hx in entry.get("macros", {}).items():
        idx = _macro_idx(slot, int(b))
        raw = bytes.fromhex(hx)
        core.auto_backup("macro", idx, m.macro_read(idx))
        m.macro_write(idx, raw)
    m.write_profile(slot, old, new)
    name = str(entry.get("name", ""))
    if m.name(slot) != name:
        m.write_name(slot, name)
    m.reload()
    if m.profile(slot) != new:
        raise core.DeviceError(T("Rücklesen von Profil {s} weicht ab.").format(s=slot))
    log.info("Profil %d wiederhergestellt (%d Makro(s))", slot, len(entry.get("macros", {})))


def restore(m, d, mapping=None):
    """Restores profiles. mapping: {slot in the file: slot on the mouse}; 1:1 if omitted."""
    validate(d)
    mapping = mapping or {int(k): int(k) for k in d["profiles"]}
    for src, dst in mapping.items():
        restore_slot(m, d["profiles"][str(src)], dst)
