"""Log for ratdws, without dependency on Qt.

- Log file:       ~/.local/state/ratdws/ratdws.log (rotating, 3 x 512 KB)
- Crash report:   ~/.local/state/ratdws/crash.log (Python traceback on SIGSEGV/SIGABRT, via faulthandler)
- Crash detection: at startup a marker file exists; if the program ends cleanly it is deleted.
  If the next start still finds it (and the process is no longer running), the run ended uncleanly.
Usage: `from ratdws_log import log` and log.info("..."). Only the program itself calls setup().
"""
import atexit, faulthandler, logging, logging.handlers, os, sys, threading

STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "ratdws")
LOG_FILE = os.path.join(STATE_DIR, "ratdws.log")
CRASH_FILE = os.path.join(STATE_DIR, "crash.log")
RUN_FLAG = os.path.join(STATE_DIR, "running")

log = logging.getLogger("ratdws")
log.addHandler(logging.NullHandler())          # without setup() (e.g. in tests) nothing happens

previous_crash = False                         # did the previous run end uncleanly?
_crash_fh = None
_handler = None


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def setup(debug=False):
    """Sets up log file, crash report and error hooks. Calling it more than once is harmless."""
    global previous_crash, _crash_fh, _handler
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
    except OSError:
        return
    if _handler is None:
        _handler = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=512 * 1024, backupCount=2,
                                                        encoding="utf-8")
        _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s", "%Y-%m-%d %H:%M:%S"))
        log.addHandler(_handler)
        log.propagate = False
    set_debug(debug)

    # detect a crash of the previous run
    try:
        old = int(open(RUN_FLAG).read().strip() or 0)
        previous_crash = old > 0 and old != os.getpid() and not _pid_alive(old)
    except (OSError, ValueError):
        previous_crash = False
    try:
        with open(RUN_FLAG, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    if previous_crash:
        log.warning("Der vorige Lauf wurde nicht sauber beendet (Absturz?). Siehe Absturzbericht.")

    # Python traceback on a hard crash (SIGSEGV, SIGABRT, ...)
    try:
        if os.path.exists(CRASH_FILE) and os.path.getsize(CRASH_FILE) > 200 * 1024:
            os.remove(CRASH_FILE)
        _crash_fh = open(CRASH_FILE, "a")
        faulthandler.enable(file=_crash_fh, all_threads=True)
    except OSError:
        pass

    def excepthook(t, v, tb):
        log.critical("Nicht abgefangener Fehler", exc_info=(t, v, tb))
        sys.__excepthook__(t, v, tb)

    def thread_hook(args):
        log.critical("Nicht abgefangener Fehler im Thread %s", getattr(args.thread, "name", "?"),
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = excepthook
    threading.excepthook = thread_hook
    atexit.register(clean_exit)
    log.info("Start (PID %d)", os.getpid())


def clean_exit():
    """Clean exit: delete the marker."""
    log.info("Beendet")
    try:
        os.remove(RUN_FLAG)
    except OSError:
        pass


def set_debug(on):
    log.setLevel(logging.DEBUG if on else logging.INFO)


def is_debug():
    return log.level == logging.DEBUG


def read_tail(max_lines=2000, only_problems=False):
    """Last lines of the log file (only warnings and errors if desired)."""
    try:
        with open(LOG_FILE, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    if only_problems:
        keep, out, ok = ("WARNING", "ERROR", "CRITICAL"), [], False
        for ln in lines:                              # continuation lines (tracebacks) stay with their message
            if len(ln) > 30 and ln[:4].isdigit():
                ok = any(k in ln[20:32] for k in keep)
            if ok:
                out.append(ln)
        lines = out
    return "\n".join(lines[-max_lines:])


def read_crash():
    try:
        with open(CRASH_FILE, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def clear(include_crash=True):
    for p in ([LOG_FILE, CRASH_FILE] if include_crash else [LOG_FILE]):
        try:
            open(p, "w").close()
        except OSError:
            pass
