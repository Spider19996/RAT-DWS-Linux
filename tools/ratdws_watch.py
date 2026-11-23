"""Reports which window is currently active (KDE/KWin only).

A short KWin script calls a D-Bus method of this program on every window change
(org.ratdws.App, method windowActivated(class, title)). The program itself does not read any windows.
"""
import os

from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusInterface

import ratdws_log as rlog
from ratdws_log import log

SERVICE = "org.ratdws.App"
PATH = "/App"
SCRIPT_NAME = "ratdws-watch"

SCRIPT = f"""
function report(w) {{
    if (!w) return;
    callDBus("{SERVICE}", "{PATH}", "{SERVICE}", "windowActivated", String(w.resourceClass), String(w.caption));
}}
workspace.windowActivated.connect(report);
report(workspace.activeWindow);
"""


@pyqtClassInfo("D-Bus Interface", SERVICE)
class _Adaptor(QDBusAbstractAdaptor):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    @pyqtSlot(str, str)
    def windowActivated(self, window_class, title):
        self.owner.changed.emit(window_class, title)


class WindowWatcher(QObject):
    changed = pyqtSignal(str, str)                       # window class, title

    def __init__(self, parent=None):
        super().__init__(parent)
        self._adaptor = _Adaptor(self)
        self.running = False
        self._script = os.path.join(rlog.STATE_DIR, "watch.js")

    def start(self):
        """Starts the watching. Returns False if KWin/D-Bus is not available."""
        if self.running:
            return True
        bus = QDBusConnection.sessionBus()
        kwin = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
        if not bus.isConnected() or not kwin.isValid():
            log.warning("Fensterüberwachung: KWin nicht erreichbar")
            return False
        if not bus.registerService(SERVICE):
            log.warning("Fensterüberwachung: Dienstname %s ist schon vergeben", SERVICE)
            return False
        bus.registerObject(PATH, self, QDBusConnection.RegisterOption.ExportAdaptors)
        os.makedirs(rlog.STATE_DIR, exist_ok=True)
        with open(self._script, "w") as f:
            f.write(SCRIPT)
        kwin.call("unloadScript", SCRIPT_NAME)           # remove leftovers of an earlier run
        reply = kwin.call("loadScript", self._script, SCRIPT_NAME)
        args = reply.arguments()
        sid = args[0] if args else -1
        if not isinstance(sid, int) or sid < 0:
            log.warning("Fensterüberwachung: KWin-Skript konnte nicht geladen werden")
            bus.unregisterObject(PATH)
            bus.unregisterService(SERVICE)
            return False
        QDBusInterface("org.kde.KWin", f"/Scripting/Script{sid}", "org.kde.kwin.Script", bus).call("run")
        self.running = True
        log.info("Fensterüberwachung gestartet")
        return True

    def stop(self):
        if not self.running:
            return
        bus = QDBusConnection.sessionBus()
        QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus).call("unloadScript", SCRIPT_NAME)
        bus.unregisterObject(PATH)
        bus.unregisterService(SERVICE)
        self.running = False
        log.info("Fensterüberwachung beendet")
