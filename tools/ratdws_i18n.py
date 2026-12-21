"""Language switching (German / English / System) for ratdws.

The source texts are German. T("Text") returns the English version for language "en", otherwise the
text itself. Texts with placeholders: T("Profil {s}").format(s=1).
The language is read at startup (file ~/.config/ratdws/lang: "system", "de" or "en";
the environment variable RATDWS_LANG takes precedence) and applies until the next start.
"""
import os

CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "ratdws")
CONF = os.path.join(CONF_DIR, "lang")
CHOICES = ("system", "de", "en")


def saved():
    """Saved setting: 'system', 'de' or 'en'."""
    v = os.environ.get("RATDWS_LANG", "").strip().lower()
    if v not in CHOICES:
        try:
            v = open(CONF).read().strip().lower()
        except OSError:
            v = "system"
    return v if v in CHOICES else "system"


def set_saved(v):
    if v not in CHOICES:
        raise ValueError(v)
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(CONF, "w") as f:
        f.write(v + "\n")


def system_lang():
    """'de' if the system language is German, otherwise 'en'."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var, "")
        if val and val != "C" and val != "POSIX":
            return "de" if val.lower().startswith("de") else "en"
    return "en"


def effective():
    s = saved()
    return system_lang() if s == "system" else s


LANG = effective()
MISSING = set()           # for tests: texts without translation (only with RATDWS_I18N_DEBUG=1)
_DEBUG = bool(os.environ.get("RATDWS_I18N_DEBUG"))

EN = {
    # --- buttons and functions
    
    "Linke Taste": "Left button", "Rechte Taste": "Right button", "Mausrad-Klick": "Wheel click",
    "Zurück": "Back", "Vor": "Forward", "Präzisions-Taste": "Precision button",
    "DPI-Taste": "DPI button", "Profil-Taste": "Profile button",
    "Mausrad kippen rechts": "Wheel tilt right", "Mausrad kippen links": "Wheel tilt left",
    "Mausrad hoch": "Wheel up", "Mausrad runter": "Wheel down",
    "Daumenrad links": "Thumb wheel left", "Daumenrad rechts": "Thumb wheel right",
    "Nächster Titel": "Next track", "Vorheriger Titel": "Previous track", "Stopp": "Stop",
    "Lauter": "Volume up", "Leiser": "Volume down", "Stumm": "Mute",
    "Browser-Startseite": "Browser home", "Rechner": "Calculator", "E-Mail": "Email",
    "Links": "Left", "Rechts": "Right", "Mitte": "Middle",
    "Maustaste": "Mouse button", "Maus": "Mouse", "Mausrad-Richtung": "Wheel direction",
    "Tastenkombination": "Key combination", "Tastatur": "Keyboard", "Medientaste": "Media key",
    "Makro": "Macro", "Precision Aim (Zielmodus)": "Precision Aim (sniper mode)",
    "DPI erhöhen": "DPI up", "DPI verringern": "DPI down", "DPI durchschalten": "Cycle DPI",
    "Profil wechseln": "Switch profile", "Profil": "Profile",
    "Kippen rechts": "Tilt right", "Kippen links": "Tilt left",
    "Sonstiges": "Other", "Deaktiviert": "Disabled",
    "Maustasten": "Mouse buttons", "Seitentasten": "Side buttons", "Zusatztasten": "Extra buttons",
    "Mausrad": "Mouse wheel", "Daumenrad": "Thumb wheel", 
    # --- messages in the core module
    "Maximal 3 Tasten plus Modifier.": "At most 3 keys plus modifiers.",
    "Keine Taste angegeben.": "No key given.",
    "Maus: ": "Mouse: ", "Taste: ": "Key: ", "Medien: ": "Media: ",
    "Profilwechsel": "Profile switch",
    "Maus nicht gefunden (Konfigurations-Interface fehlt).":
        "Mouse not found (configuration interface missing).",
    "Name zu lang (max. 32 Zeichen).": "Name too long (max. 32 characters).",
    "Makro wählen": "Select macro", 
    "Maustaste 1..5": "Mouse button 1..5",
    "Unbekannt (Code 0x{c:02x})": "Unknown (code 0x{c:02x})",
    "Rad {d}": "Wheel {d}",
    "Keine Berechtigung für {path} (udev-Regel installiert?)":
        "No permission for {path} (udev rule installed?)",
    
    "Lesen Slot {slot} @{idx}": "Reading slot {slot} @{idx}",
    "Schreiben Slot {slot} @{idx}": "Writing slot {slot} @{idx}",
    "Makro lesen @{a}": "Reading macro @{a}", "Makro schreiben @{a}": "Writing macro @{a}",
    "Unbekannte Taste: {part!r}": "Unknown key: {part!r}",
    "Tastencode {v} nicht erlaubt": "Key code {v} not allowed",
    "Unbekannter Schritt {kind}": "Unknown step {kind}",
    "Unbekanntes Makro-Byte 0x{c:02x} bei {i}": "Unknown macro byte 0x{c:02x} at {i}",
    # --- user interface
    "Taste loslassen": "Release key",
    "Maustaste loslassen": "Release mouse button",
    "hoch": "up", "runter": "down",
    
    "Makro bearbeiten": "Edit macro", "Makro bearbeiten …": "Edit macro …",
    
    
    "Unbekannt (unverändert)": "Unknown (unchanged)", 
    "Auf Maus aktivieren": "Activate on mouse", "Werkseinstellung": "Factory defaults",
    "Neu laden": "Reload", "Tasten": "Buttons",
    "Anwenden": "Apply",
    "Komplett neu schreiben …": "Rewrite completely …", "Sichern …": "Back up …", "Wiederherstellen …": "Restore …",
    "Vor jedem Schreiben auf die Maus wird der alte Zustand gesichert.": "Before every write to the mouse the old state is backed up.",
    "Projekt:": "Project:",
    "Ungespeicherte Änderungen": "Unsaved changes",
    
    "Backups behalten:": "Keep backups:",
    "Ältere Backups werden automatisch gelöscht. Der Ausgangszustand jedes Profils bleibt zusätzlich immer erhalten.": "Older backups are deleted automatically. The original state of each profile is always kept in addition.",
    "Auf Maus anwenden": "Apply to mouse",
    "Abfragerate:": "Polling rate:",
    "Angle Snapping (Geraden glätten)": "Angle snapping (smooth straight lines)",
    "Taste auf Standard": "Reset button to default", 
    "Fehler": "Error",
    "● = auf der Maus aktives Profil": "● = profile active on the mouse",
    "Verbunden": "Connected", "Warte auf die Maus – bitte kurz bewegen": "Waiting for the mouse – move it briefly", "Wechsle Profil …": "Switching profile …", 
    "Hinzufügen": "Add", "Entfernen": "Remove", "Hoch": "Up", "Runter": "Down",
    "Funktion:": "Function:", "Profil:": "Profile:", "Taste": "Button", "Funktion": "Function",
    
    "Demo-Modus – ohne Maus, nichts wird gesendet.": "Demo mode – no mouse, nothing is sent.",
    "Achtung: Die linke Taste ist nicht mehr Linksklick.": "Warning: the left button is no longer a left click.",
    "Noch leer.": "Still empty.", "Name": "Name", "Keine Änderungen.": "No changes.",
    "Name zu lang": "Name too long",
    "Der Profilname darf höchstens 32 Zeichen haben.": "The profile name may have at most 32 characters.",
    
    "Diese Funktion hat keine Einstellungen.": "This function has no settings.",
    "Maustaste:": "Mouse button:", "Richtung:": "Direction:",
    "Belegt die Rad-Richtung. Damit lässt sich z. B. Rad hoch/runter vertauschen.":
        "Assigns a wheel direction, e.g. to swap wheel up/down.",
    "Tasten:": "Keys:", "Klick ins Feld und drück die Tasten, die die Maus senden soll (bis zu 3 plus Strg, Umschalt, Alt, Win).":
        "Click into the field and press the keys the mouse should send (up to 3 plus Ctrl, Shift, Alt, Win).",
    "Hier die Tasten drücken …": "Press the keys here …", "z. B. Strg+A": "e.g. Ctrl+A",
    "Als Text eingeben, z. B. Strg+A (für Tasten, die KDE selbst abfängt)": "Enter as text, e.g. Ctrl+A (for keys that KDE intercepts itself)",
    "Taste aus einer Liste wählen (auch F13 bis F24 und andere Tasten, die es auf vielen Tastaturen nicht gibt)": "Choose a key from a list (also F13 to F24 and other keys that many keyboards do not have)",
    "Taste auswählen": "Choose key",
    "Zusatztasten (gehalten, auch allein möglich)": "Modifier keys (held, can also be used alone)",
    "Funktionstasten": "Function keys",
    "Navigation": "Navigation",
    "Sondertasten": "Special keys",
    "Ziffernblock": "Numpad",
    "Buchstaben": "Letters",
    "Ziffern": "Digits",
    "Auswahl: {k}": "Selection: {k}",
    "Noch nichts ausgewählt.": "Nothing selected yet.",
    "Medientaste:": "Media key:",
    "Solange die Taste gehalten wird, wechselt die Maus auf diese DPI.":
        "While the button is held, the mouse switches to this DPI.",
    "Ungespeicherte Änderungen: ": "Unsaved changes: ",
    "Die linke Taste ist nicht mehr Linksklick. Dann lässt sich die Maus schwer bedienen. Trotzdem schreiben?":
        "The left button is no longer a left click. The mouse will be hard to use. Write anyway?",
    "Eingabe prüfen": "Check input",
    "Das Profil auf der Maus hat sich geändert. Bitte neu laden.":
        "The profile on the mouse has changed. Please reload.",
    
    
    "ohne Namen": "unnamed",
    # --- user interface with placeholders
    "Lese Profil {slot} …": "Reading profile {slot} …",
    "Schreibe Profil {slot} …": "Writing profile {slot} …",
    "Profil {s}": "Profile {s}", "Profil {s} – {n}": "Profile {s} – {n}",
    "DPI-Stufe {n}:": "DPI level {n}:",
    "Makro: {name}": "Macro: {name}",
    "{a} Schritte beim Drücken, {b} beim Loslassen": "{a} steps on press, {b} on release",
    "{n} Byte": "{n} byte(s)", "{n} Makro(s)": "{n} macro(s)",
    "Rücklesen weicht ab. Backup: {bk}": "Read-back differs. Backup: {bk}",
    
    
    "Profil {slot} im Editor auf Werkseinstellung setzen?\nGeschrieben wird erst mit „Auf Maus anwenden“.":
        "Reset profile {slot} to factory defaults in the editor?\nNothing is written until “Apply to mouse”.",
    # --- macro editor
    "Taste {k} drücken": "Press key {k}", "Taste {k} loslassen": "Release key {k}",
    
    "Medien: {n}": "Media: {n}", "Taste {k} antippen": "Tap key {k}", 
    "Taste antippen": "Tap key", "Text eintippen": "Type text", "Mausklick": "Mouse click",
    "Taste drücken und halten": "Press and hold key", "Maustaste drücken und halten": "Press and hold mouse button",
    "Pause zwischen den Zeichen": "Pause between characters",
    
    
    
    "Alle löschen": "Delete all", "Alle Schritte dieser Liste löschen?": "Delete all steps in this list?",
    "Ungültiger Schritt in der Datei: {s}": "Invalid step in the file: {s}",
    "Einmal abspielen, wenn ich die Taste drücke": "Play once when I press the button",
    "Wiederholen, solange ich die Taste gedrückt halte": "Repeat while I hold the button",
    "Ablauf": "Sequence",
    "Diese Schritte laufen ab, sobald du die Taste drückst, von oben nach unten.":
        "These steps run as soon as you press the button, from top to bottom.",
    "Erweitert: zusätzlich beim Loslassen": "Advanced: also on release",
    
    
    "Belegt {n} Byte auf der Maus": "Uses {n} bytes on the mouse",
    "Makro (*.json)": "Macro (*.json)",
    "Aufnehmen": "Record", "Stopp": "Stop",
    "Tasten, die du jetzt drückst, werden als Schritte aufgenommen": "Keys you press now are recorded as steps",
    "Pausen mit aufnehmen": "Record pauses",
    "Auch die Zeit zwischen den Tastendrücken speichern": "Also store the time between key presses",
    "Aufnahme läuft: Drücke jetzt deine Tasten. Zum Beenden auf „Stopp“ klicken.":
        "Recording: press your keys now. Click “Stop” to finish.",
    "Linke Maustaste": "Left mouse button", "Rechte Maustaste": "Right mouse button",
    "Mittlere Maustaste (Rad)": "Middle mouse button (wheel)", "Maustaste Zurück": "Back mouse button",
    "Maustaste Vor": "Forward mouse button", "{name} drücken": "Press {name}",
    "{name} loslassen": "Release {name}", "Mausklick: {name}": "Click: {name}",
    # --- macros tab and settings, tray
    'Pause': 'Pause',
    'Pause {v} ms': 'Pause {v} ms',
    'Name:': 'Name:',
    'In Bibliothek speichern': 'Save to library',
    'Aus Bibliothek laden …': 'Load from library …',
    'Neues Makro': 'New macro',
    'Makro aus Bibliothek wählen': 'Choose macro from library',
    'Noch keine Makros gespeichert. Lege mit „Neu“ eines an oder speichere eines im Makro-Editor mit „In Bibliothek speichern“.': 'No macros saved yet. Create one with “New” or save one in the macro editor with “Save to library”.',
    'Auf Taste legen …': 'Assign to button …',
    'Auf Taste legen': 'Assign to button',
    'Umbenennen': 'Rename',
    'Neuer Name (höchstens 21 Zeichen):': 'New name (at most 21 characters):',
    'Makros importieren': 'Import macros',
    'Makro exportieren': 'Export macro',
    'Makros': 'Macros',
    'Einstellungen': 'Settings',
    'Sprache': 'Language',
    'Tray-Symbol': 'Tray icon',
    'Tray-Symbol anzeigen': 'Show tray icon',
    'Beim Schließen des Fensters im Tray weiterlaufen': 'Keep running in the tray when the window is closed',
    'Programm': 'Program',
    
    
    'Fenster anzeigen': 'Show window',
    'Fenster verbergen': 'Hide window',
    'Beenden': 'Quit',
    'Hier liegen deine gespeicherten Makros. Sie gehören zu keinem Profil: Mit „Auf Taste legen“ kopierst du eines auf eine Taste des aktuellen Profils.': 'Your saved macros live here. They belong to no profile: “Assign to button” copies one onto a button of the current profile.',
    'Schritte': 'Steps',
    'Größe': 'Size',
    'Wiederholt, solange die Taste gehalten wird': 'Repeats while the button is held',
    'Läuft einmal beim Drücken der Taste': 'Runs once when the button is pressed',
    '— beim Loslassen —': '— on release —',
    
    'Gespeichert als „{name}“. Du findest es im Reiter „Makros“.': 'Saved as “{name}”. You will find it in the “Macros” tab.',
    'Die Bibliothek ist noch leer.': 'The library is still empty.',
    'Neu': 'New',
    'Bearbeiten': 'Edit',
    'Duplizieren': 'Duplicate',
    'Löschen': 'Delete',
    'Importieren …': 'Import …',
    'Exportieren …': 'Export …',
    'Ordner öffnen': 'Open folder',
    
    'Auf diesem System ist kein Tray verfügbar.': 'No tray is available on this system.',
    'Ungespeicherte Änderungen gehen dabei verloren. Fortfahren?': 'Unsaved changes will be lost. Continue?',
    
    'Makro „{name}“ liegt jetzt auf „{button}“. Mit „Auf Maus anwenden“ übertragen.': 'Macro “{name}” is now on “{button}”. Transfer it with “Apply to mouse”.',
    '{name} – {n} Schritte, {b} Byte': '{name} – {n} steps, {b} bytes',
    '{b} Byte': '{b} bytes',
    'Ein Makro namens „{name}“ gibt es schon. Überschreiben?': 'A macro named “{name}” already exists. Overwrite?',
    'Makro „{name}“ endgültig aus der Bibliothek löschen?\nAuf der Maus gespeicherte Kopien bleiben unverändert.': 'Permanently delete macro “{name}” from the library?\nCopies stored on the mouse stay unchanged.',
    'Profil {s} – {n} aktivieren': 'Activate profile {s} – {n}',
    'Profil {s} aktivieren': 'Activate profile {s}',
    ' (Kopie)': ' (copy)',
    
    
    'Auf welche Taste von Profil {slot} soll das Makro?': 'Which button of profile {slot} should trigger the macro?',
    'Die linke Taste würde kein normaler Linksklick mehr sein. Dann lässt sich die Maus schwer bedienen. Trotzdem?': 'The left button would no longer be a normal left click. The mouse will be hard to use. Continue anyway?',
    
    # --- log and info
    ' (Systemsprache)': ' (system language)',
    '(Das Log ist noch leer.)': '(The log is still empty.)',
    'Absturzbericht': 'Crash report',
    'Absturzbericht …': 'Crash report …',
    'Aktives Profil:': 'Active profile:',
    'Aktualisieren': 'Refresh',
    'Ausführlich (Debug)': 'Verbose (debug)',
    'Automatisch aktualisieren': 'Refresh automatically',
    'Backups:': 'Backups:',
    'Dateien und Ordner': 'Files and folders',
    'Demo-Modus (keine Maus)': 'Demo mode (no mouse)',
    'Ein Absturzbericht entsteht nur bei harten Abstürzen (z. B. SIGABRT). Fehlermeldungen von Qt stehen zusätzlich im Log.': 'A crash report is only created on hard crashes (e.g. SIGABRT). Qt error messages are also in the log.',
    'Einstellungen:': 'Settings:',
    'Fenstersystem:': 'Window system:',
    'Firmware Dongle:': 'Dongle firmware:',
    'Firmware Maus:': 'Mouse firmware:',
    'Gerät:': 'Device:',
    'Info': 'Info',
    'Inoffizielles Linux-Programm für die Mad Catz R.A.T. DWS. Keine Verbindung zu Mad Catz oder Saitek.': 'Unofficial Linux program for the Mad Catz R.A.T. DWS. No connection to Mad Catz or Saitek.',
    'Kein Absturzbericht vorhanden.': 'No crash report available.',
    'Kopieren': 'Copy',
    'Lese Geräteinfo …': 'Reading device info …',
    'Log': 'Log',
    'Log in die Zwischenablage kopiert.': 'Log copied to the clipboard.',
    'Log leeren': 'Clear log',
    'Log und Absturzbericht löschen?': 'Delete log and crash report?',
    'Logdatei:': 'Log file:',
    'Logdatei: {p}': 'Log file: {p}',
    'Makro-Bibliothek:': 'Macro library:',
    'Nicht verbunden: {e}': 'Not connected: {e}',
    'Nur Warnungen und Fehler': 'Warnings and errors only',
    'Schließen': 'Close',
    'Schreibt zusätzlich jeden Befehl an die Maus ins Log. Das Log wird dadurch sehr groß.': 'Also writes every command to the mouse into the log. This makes the log very large.',
    'Status:': 'Status:',
    'Systeminfo in die Zwischenablage kopiert.': 'System info copied to the clipboard.',
    'Systeminfo kopieren': 'Copy system info',
    
    'Version:': 'Version:',
    '⚠ Der letzte Lauf des Programms endete unsauber (Absturz?). Details stehen im Absturzbericht.': '⚠ The last run of the program ended uncleanly (crash?). Details are in the crash report.',
    'Maus:': 'Mouse:',
    'Maus wechseln': 'Switch mouse',
    'Neu suchen': 'Search again',
    'Keine Maus gefunden.': 'No mouse found.',
    'Mehrere Mäuse angeschlossen: Welche soll bearbeitet werden?': 'Several mice connected: which one should be edited?',
    
    'R.A.T. DWS (USB {port})': 'R.A.T. DWS (USB {port})',
    'Die gewählte Maus ist nicht angeschlossen.': 'The selected mouse is not connected.',
    'Log anzeigen …': 'Show log …',
    'Anschluss:': 'Port:',
    
    
    'Nach dem Wechsel startet das Fenster neu.': 'The window restarts after the change.',
    'Bei mehreren Mäusen merkt sich die Auswahl den USB-Anschluss.': 'With several mice the choice remembers the USB port.',
    
    
    
    'Text zum Tippen': 'Text to type',
    'Profil an der Maus gewechselt: {s}': 'Profile switched on the mouse: {s}',
    'DPI: {dpi} (Stufe {lvl})': 'DPI: {dpi} (level {lvl})',
    'Funk getrennt': 'Wireless disconnected',
    'Funkverbindung: verbunden': 'Wireless connection: connected',
    'Funkverbindung: getrennt': 'Wireless connection: disconnected',
    
    
    
    'Sicherung': 'Backup',
    'Alle Profile': 'All profiles',
    
    
    'Speichert Profil 1 bis 4 mit Namen und den benutzten Makros in einer Datei. Vor dem Zurückspielen legt das Programm automatisch ein Backup an.': 'Saves profiles 1 to 4 with names and the macros they use in one file. The program creates a backup automatically before restoring.',
    'Aktuelles Profil': 'Current profile',
    
    
    'Mit einer Profildatei lässt sich ein Profil auf einem anderen Rechner oder einer anderen Maus verwenden.': 'A profile file lets you use a profile on another computer or another mouse.',
    'Automatische Backups': 'Automatic backups',
    
    
    'Sicherung (*.json)': 'Backup (*.json)',
    'Alle Profile sichern': 'Back up all profiles',
    'Gesichert: {p}': 'Saved: {p}',
    'Sichere alle Profile …': 'Backing up all profiles …',
    'Sicherung wiederherstellen': 'Restore backup',
    'Profile {slots} auf der Maus mit dem Stand der Datei überschreiben?\n\nVorher wird automatisch ein Backup angelegt.': 'Overwrite profiles {slots} on the mouse with the state in the file?\n\nA backup is created automatically first.',
    'Stelle Profile wieder her …': 'Restoring profiles …',
    'Sicherung wiederhergestellt.': 'Backup restored.',
    'Profil exportieren': 'Export profile',
    'Exportiert: {p}': 'Exported: {p}',
    'Exportiere Profil {slot} …': 'Exporting profile {slot} …',
    'Profil importieren': 'Import profile',
    'Profil {src} aus der Datei in Profil {slot} auf der Maus schreiben?\n\nVorher wird automatisch ein Backup angelegt.': 'Write profile {src} from the file to profile {slot} on the mouse?\n\nA backup is created automatically first.',
    'Importiere Profil …': 'Importing profile …',
    'Profil importiert.': 'Profile imported.',
    'Das ist keine Sicherungsdatei dieses Programms.': 'This is not a backup file of this program.',
    'Unbekannte Version der Sicherungsdatei: {v}': 'Unknown backup file version: {v}',
    'Die Sicherungsdatei enthält keine Profile.': 'The backup file contains no profiles.',
    'Ungültiger Profilplatz in der Datei: {k}': 'Invalid profile slot in the file: {k}',
    'Profil {k} in der Datei ist beschädigt.': 'Profile {k} in the file is damaged.',
    'Profil {k}: falsche Datenlänge.': 'Profile {k}: wrong data length.',
    'Profil {k}: Name zu lang.': 'Profile {k}: name too long.',
    'Profil {k}: ungültiges Makro.': 'Profile {k}: invalid macro.',
    'Rücklesen von Profil {s} weicht ab.': 'Read-back of profile {s} differs.',
    'Regel für ein Programm': 'Rule for a program',
    'Fensterklasse, z. B. firefox': 'Window class, e.g. firefox',
    'Programm:': 'Program:',
    'Profil:': 'Profile:',
    'Zuletzt erkanntes Programm übernehmen: {p}': 'Use last detected program: {p}',
    'Die Regel gilt, wenn dieser Text in der Fensterklasse des aktiven Programms vorkommt (Groß-/Kleinschreibung egal). Die Klasse siehst du im Reiter „Automatik“ unter „Zuletzt erkannt“.': 'The rule applies when this text appears in the window class of the active program (case does not matter). You can see the class in the “Automation” tab under “Last detected”.',
    'Automatik': 'Automation',
    'Profil automatisch nach dem aktiven Programm wechseln': 'Switch profile automatically by the active program',
    'Programm (Fensterklasse)': 'Program (window class)',
    'Profil': 'Profile',
    'Hinzufügen …': 'Add …',
    'Bearbeiten …': 'Edit …',
    'Entfernen': 'Remove',
    'Wenn kein Programm passt:': 'If no program matches:',
    'Profil nicht wechseln': 'Do not switch profile',
    
    'Die Fensterüberwachung geht hier nicht (KDE nötig).': 'Window monitoring does not work here (KDE required).',
    'Zuletzt erkannt: {c}': 'Last detected: {c}',
    'Zuletzt erkannt: (noch nichts)': 'Last detected: (nothing yet)',
    'Automatisch: Profil {s} für {c}': 'Automatic: profile {s} for {c}',
    'Benachrichtigungen': 'Notifications',
    'Beim Anmelden automatisch starten (minimiert im Tray, falls aktiv)': 'Start automatically at login (minimized to tray if enabled)',
    'Profilwechsel': 'Profile switch',
    'Speichern': 'Save',
    'Abbrechen': 'Cancel',
    'Standard (KDE)': 'Default (KDE)',
    'Anzeigedauer in Sekunden; 0 = Einstellung des Desktops (KDE).': 'Display time in seconds; 0 = desktop (KDE) setting.',
    'Anzeigedauer:': 'Display time:',
    'DPI-Stufe': 'DPI level',
    'Funkverbindung': 'Wireless connection',
    'Testen': 'Test',
    'R.A.T. DWS': 'R.A.T. DWS',
    
    'Profil {s} aktiv': 'Profile {s} active',
    'Profil der Maus gewechselt': 'Mouse profile switched',
    'DPI-Stufe {lvl}': 'DPI level {lvl}',
    '{dpi} DPI': '{dpi} DPI',
    
    'Profil umbenennen': 'Rename profile',
    'Name von Profil {s} (höchstens 32 Zeichen):': 'Name of profile {s} (at most 32 characters):',
    'USB-ID': 'USB ID',
    
    'Gespeichert.': 'Saved.',
    'Das Profil wurde noch nicht von der Maus gelesen. Bitte „Neu laden“.': 'The profile has not been read from the mouse yet. Please click “Reload”.',
    'Diese Schritte laufen ab, sobald du die Maustaste wieder loslässt. Beispiel: Beim Drücken wird die Taste W gedrückt und gehalten, beim Loslassen wird W losgelassen. So bleibt W genau so lange gedrückt, wie du die Maustaste hältst. Meist braucht man das nicht.': 'These steps run as soon as you release the mouse button again. Example: on press the key W is pressed and held, on release W is released. So W stays pressed exactly as long as you hold the mouse button. Usually not needed.',
    'Keine Antwort der Maus: {what}. Die Funkmaus schläft oder ist aus: kurz bewegen und noch einmal versuchen.': 'No response from the mouse: {what}. The wireless mouse is asleep or off: move it briefly and try again.',
    
    'Profil komplett neu schreiben': 'Rewrite profile completely',
    'Alle Werte von Profil {slot} werden neu auf die Maus geschrieben, auch die unveränderten, samt Name und Makros. Vorher wird automatisch ein Backup angelegt. Fortfahren?': 'All values of profile {slot} will be written to the mouse again, including unchanged ones, with name and macros. A backup is created automatically first. Continue?',
    'Haftungsausschluss: Dieses Programm schreibt direkt in die Maus. Falsche oder unterbrochene Schreibvorgänge können die Maus unbrauchbar machen. Benutzung auf eigene Gefahr, ohne jede Gewähr.': 'Disclaimer: This program writes directly to the mouse. Wrong or interrupted writes can render the mouse unusable. Use at your own risk, without any warranty.',
    'Lizenz: GNU General Public License Version 3 (GPL-3.0-or-later). Freie Software, ohne Gewähr. Den Lizenztext findest du in der Datei LICENSE.': 'License: GNU General Public License version 3 (GPL-3.0-or-later). Free software, without warranty. The license text is in the file LICENSE.',
    'Wichtiger Hinweis': 'Important notice',
    'Verstanden, auf eigene Gefahr': 'Understood, at my own risk',
    'Bitte vor der ersten Benutzung lesen': 'Please read before first use',
    # --- language selection
    "Zeichen {ch!r} wird nicht unterstützt (nur a-z, 0-9, Leerzeichen, Enter, Tab).": "Character {ch!r} is not supported (only a-z, 0-9, space, enter, tab).",
    "Ja": "Yes", "Nein": "No", "Abbrechen": "Cancel", "Sprache:": "Language:", "System": "System", "Deutsch": "Deutsch", "English": "English",
    
    "Sprache wechseln": "Change language",
    
}


def T(s):
    """Translates a German source text into the selected language."""
    if LANG != "en":
        return s
    r = EN.get(s)
    if r is None:
        if _DEBUG and any(ch.isalpha() for ch in s):
            MISSING.add(s)
        return s
    return r
