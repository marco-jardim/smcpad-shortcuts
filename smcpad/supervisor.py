"""Keeps the service running, restarting it whenever it ends."""
import ctypes
import logging
import os
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler

from . import config

MAX_DELAY = 30
STABLE_AFTER = 60
log = logging.getLogger("smcpad.supervisor")


def next_delay(delay, uptime):
    """Back off on repeated failures; start over after a stable run."""
    return 1 if uptime >= STABLE_AFTER else min(delay * 2, MAX_DELAY)


def run():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "Local\\smcpad-shortcuts-supervisor")
    if ctypes.get_last_error() == 183:
        return 0
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[RotatingFileHandler(config.HOME / "supervisor.log",
                                                      maxBytes=200_000, backupCount=1,
                                                      encoding="utf-8")])
    command = [sys.executable, "-m", "smcpad", "run", "--parent", str(os.getpid())]
    delay = 0.5
    while True:
        started = time.monotonic()
        try:
            code = subprocess.Popen(command, cwd=config.HOME,
                                    creationflags=subprocess.CREATE_NO_WINDOW).wait()
        except OSError as error:
            code = error
        delay = next_delay(delay, time.monotonic() - started)
        log.warning("service ended (%s); restarting in %s s", code, delay)
        time.sleep(delay)
