#!/usr/bin/env python3
"""Read-only test for the Mad Catz R.A.T. DWS (0738:0c09).

Sends query commands (firmware version, active profile, read profile data)
and shows the raw answers. Writes NO profile data.

Usage:   sudo python3 tools/probe.py            (device is found automatically)
         sudo python3 tools/probe.py /dev/hidraw12
"""
import fcntl, glob, os, sys, time

REPORT_ID = 0x0C
LEN = 9


def _ioc(nr, size):  # _IOC(_IOC_READ|_IOC_WRITE, 'H', nr, size)
    return (3 << 30) | (size << 16) | (ord("H") << 8) | nr


def find_node():
    for d in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            uevent = open(d + "/device/uevent").read()
            desc = open(d + "/device/report_descriptor", "rb").read()
        except OSError:
            continue
        if "00000738:00000C09" in uevent.upper():
            # config interface: feature report 0x0C (85 0c 95 08 b1 01)
            if bytes.fromhex("850c9508b101") in desc:
                return "/dev/" + os.path.basename(d)
    return None


class Mouse:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR)

    def set_feature(self, data):
        buf = bytearray(LEN)
        buf[0] = REPORT_ID
        buf[1:1 + len(data)] = data
        fcntl.ioctl(self.fd, _ioc(0x06, LEN), buf)

    def get_feature(self):
        buf = bytearray(LEN)
        buf[0] = REPORT_ID
        fcntl.ioctl(self.fd, _ioc(0x07, LEN), buf)
        return bytes(buf)

    def command(self, data, tries=3):
        for _ in range(tries):
            self.set_feature(data)
            time.sleep(0.04)
            for _ in range(10):
                resp = self.get_feature()
                if 0xB0 in resp[:2]:
                    return resp
                time.sleep(0.04)
        return None


def hexs(b):
    return " ".join(f"{x:02x}" for x in b) if b else "(keine Antwort)"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else find_node()
    if not path:
        sys.exit("Konfigurations-Interface nicht gefunden (Maus eingesteckt?)")
    print("Device:", path)
    m = Mouse(path)

    print("Maus-Firmware      :", hexs(m.command([0xC4, 0x08, 0x02])))
    print("Dongle-Firmware    :", hexs(m.command([0xC4, 0x08])))
    print("Aktives Profil     :", hexs(m.command([0xDD, 0x10])))
    for slot in (1, 2, 3, 4):
        print(f"Profil {slot}, Offset 0..3 :", hexs(m.command([0xDD, 0x00, slot])))


if __name__ == "__main__":
    main()
