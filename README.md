# R.A.T. DWS for Linux

An unofficial configuration tool for the **Mad Catz R.A.T. DWS** wireless mouse (USB `0738:0c09`, dongle),
written in Python with PyQt6. Simple KDE-style window (German and English), plus a command line tool.
Not affiliated with Mad Catz or Saitek.

> **Use at your own risk.** The program writes directly into the mouse and can make it unusable.
> Every write is preceded by an automatic backup and verified by reading back, but there is no warranty.

<p align="center">
  <img src="docs/screenshots/buttons.png" width="45%" alt="Buttons">
  <img src="docs/screenshots/macros.png" width="45%" alt="Macros">
</p>

## Features

- Buttons: mouse buttons, keys and key combinations, media keys, DPI and profile functions, wheel directions
- Sensor: 4 DPI levels, polling rate (125 / 250 / 500 / 1000 Hz), angle snapping
- Macros: record, edit or type text; library with import / export; macros run on the mouse itself
- 4 profiles with names, backup / restore, export / import, factory reset
- Automatic profile switching by the active program (KDE)
- Notifications on profile or DPI change, tray icon, single instance
- Command line: `tools/ratdws.py` (read, backup, restore, write with `--apply`)

## Install (3 steps)

You need a Linux PC (KDE Plasma recommended) and the mouse's USB dongle plugged in.

1. **Download** this project (green *Code* button on GitHub → *Download ZIP*) and unpack it, or run
   `git clone https://github.com/Spider19996/RAT-DWS-Linux.git`.
2. **Open a terminal in the unpacked folder** and run:

   ```bash
   ./install.sh
   ```

   It installs what is missing (Python's PyQt6), lets your user talk to the mouse (asks for your password once)
   and adds **R.A.T. DWS** to your application menu.
3. **Start "R.A.T. DWS"** from the application menu. If the mouse is not found, unplug the dongle and plug it in again.

Please keep the folder where it is, the menu entry points to it. To remove everything again: `./install.sh --uninstall`.

If `./install.sh` says "permission denied", run `sh install.sh` instead.

## Using the command line (optional)

```bash
python3 tools/ratdws_gui.py                           # the program
python3 tools/ratdws_gui.py --demo docs/profile1.bin  # look around without a mouse
python3 tools/ratdws.py --help                        # command line tool
```

Language: gear icon at the bottom right of the window, or `RATDWS_LANG=en python3 tools/ratdws_gui.py`.
Window class is `ratdws` (for KWin rules).

## Safety

- Before every write the old state is saved to `~/.local/share/ratdws/backups/` (the number of kept backups is
  configurable, the original state of each profile is always kept), then the result is read back and compared.
- Restore: `python3 tools/ratdws.py restore SLOT FILE --apply`, factory reset: `python3 tools/ratdws.py reset SLOT --apply`.
- The wireless mouse sleeps after a short pause; the first command can take several seconds.

## Protocol

The USB feature-report protocol is documented in [docs/PROTOCOL.md](docs/PROTOCOL.md). `docs/profile1-4.bin` are
factory profile dumps. Contributions and notes from other firmware versions are welcome.

## License

GNU General Public License version 3 or later, see [LICENSE](LICENSE).
