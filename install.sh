#!/bin/sh
# R.A.T. DWS for Linux - installer. Run it with:  ./install.sh
# Remove again with:                               ./install.sh --uninstall
set -e
cd "$(dirname "$0")"
APPDIR=$(pwd)
RULE=/etc/udev/rules.d/70-ratdws.rules
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/ratdws.svg"
DESKTOP="$HOME/.local/share/applications/ratdws.desktop"

say() { printf '\n==> %s\n' "$1"; }
as_root() { if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi; }

if [ "$1" = "--uninstall" ]; then
    say "Removing R.A.T. DWS (your settings and backups in ~/.local/share/ratdws stay)"
    rm -f "$ICON" "$DESKTOP"
    [ -f "$RULE" ] && as_root rm -f "$RULE" && as_root udevadm control --reload-rules
    echo "Done. You can delete this folder now."
    exit 0
fi

say "1/4  Checking Python"
if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 is missing. Please install it with your package manager and run this again."
    exit 1
fi

say "2/4  Checking PyQt6 (the window toolkit)"
if ! python3 -c "import PyQt6.QtWidgets" >/dev/null 2>&1; then
    echo "PyQt6 is missing, installing it (your password may be asked)."
    if command -v apt >/dev/null 2>&1; then as_root apt install -y python3-pyqt6
    elif command -v dnf >/dev/null 2>&1; then as_root dnf install -y python3-pyqt6
    elif command -v pacman >/dev/null 2>&1; then as_root pacman -S --needed --noconfirm python-pyqt6
    elif command -v zypper >/dev/null 2>&1; then as_root zypper install -y python3-qt6
    else
        echo "Could not detect your package manager. Please install PyQt6 for Python 3 and run this again."
        exit 1
    fi
fi

say "3/4  Allowing your user to talk to the mouse (your password is asked once)"
as_root cp packaging/70-ratdws.rules "$RULE"
as_root udevadm control --reload-rules
as_root udevadm trigger --action=add --subsystem-match=hidraw

say "4/4  Adding R.A.T. DWS to your application menu"
mkdir -p "$(dirname "$ICON")" "$(dirname "$DESKTOP")"
cp packaging/ratdws.svg "$ICON"
sed "s|@APPDIR@|$APPDIR|" packaging/ratdws.desktop > "$DESKTOP"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

say "Done!"
echo "Start 'R.A.T. DWS' from your application menu (or run: python3 tools/ratdws_gui.py)."
echo "If the program does not find the mouse, unplug the dongle and plug it in again."
echo "Do not move or delete this folder - the menu entry points to it."
