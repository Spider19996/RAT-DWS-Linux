#!/usr/bin/env python3
"""Reads all profiles (slots 1-4) of the R.A.T. DWS completely. Read-only.

Usage:   sudo python3 tools/dump_profile.py [/dev/hidrawN]
"""
import importlib.util, os, sys

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("probe", os.path.join(here, "probe.py"))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

DATA_LEN = 115
NAME_START, NAME_LEN = 191, 65


def read_range(m, slot, start, length):
    """Reads DWORDs (0xDD), the rest byte by byte (0xDF)."""
    out = bytearray()
    num = 0
    while num < length:
        idx = start + num
        if num < length - 3:
            r = m.command([0xDD, idx, slot])
            ok = r and r[1] == 0xC0 and r[2] == idx and r[3] == slot
            out += r[4:8] if ok else b"\xee" * 4
            num += 4
        else:
            r = m.command([0xDF, idx, slot])
            ok = r and r[1] == 0xC0 and r[2] == idx and r[3] == slot
            out.append(r[4] if ok else 0xEE)
            num += 1
    return bytes(out)


def hexdump(b, base=0):
    for i in range(0, len(b), 16):
        chunk = b[i:i + 16]
        print(f"  {base + i:3d}: " + " ".join(f"{x:02x}" for x in chunk))


def decode(d):
    pr = d[114]
    rate = {1: 1000, 2: 500, 4: 250, 8: 125}.get(pr & 0x0F, "?")
    print(f"  Angle Snap      : {d[2]}")
    print(f"  Polling-Rate    : {rate} Hz (Byte114=0x{pr:02x})")
    print("  DPI-Stufen (ab Offset 4, je Y,X):")
    for i in range(4, 28, 4):
        y = int.from_bytes(d[i:i + 2], "little")
        x = int.from_bytes(d[i + 2:i + 4], "little")
        print(f"    @{i:2d}: Y={(y + 1) * 100:5d}  X={(x + 1) * 100:5d}   raw {d[i:i+4].hex(' ')}")
    print("  Tasten (ab Offset 28, je 6 Byte):")
    names = ["L", "R", "Middle", "Back", "Forward", "Precision", "DPI", "Profile",
             "Daumen L", "Daumen R", "Rad hoch", "Rad runter", "Tilt L", "Tilt R"]
    for k, n in enumerate(names):
        off = 28 + 6 * k
        print(f"    {n:10s} @{off:3d}: {d[off:off+6].hex(' ')}")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else probe.find_node()
    if not path:
        sys.exit("Konfigurations-Interface nicht gefunden")
    m = probe.Mouse(path)
    print("Device:", path)
    for slot in (1, 2, 3, 4):
        print(f"\n=== Profil {slot} ===", flush=True)
        d = read_range(m, slot, 0, DATA_LEN)
        n = read_range(m, slot, NAME_START, NAME_LEN)
        name = n[1:1 + min(n[0], 64)].decode("utf-16-le", "replace") if n[0] != 0xEE else "?"
        print(f"  Name: {name!r}  (length byte {n[0]})")
        hexdump(d)
        decode(d)
        out = os.path.join(here, "..", "docs", f"profile{slot}.bin")
        with open(out, "wb") as f:
            f.write(d)
        if os.environ.get("SUDO_UID"):  # file should belong to the user, not root
            os.chown(out, int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))


if __name__ == "__main__":
    main()
