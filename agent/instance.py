"""Keep one running copy per data folder. A second launch shows the first window."""

import ctypes
import hashlib
import os
import time

import pywintypes
import win32api
import win32con
import win32event
import winerror


def event_name(folder):
    path = os.path.normcase(os.path.abspath(folder))
    return "Local\\HALO-" + hashlib.sha256(path.encode()).hexdigest()[:24]


def open_event(name):
    """An event of the running copy, or None. Never creates one."""
    try:
        return win32event.OpenEvent(win32event.EVENT_MODIFY_STATE, False, name)
    except pywintypes.error as exc:
        if exc.winerror != winerror.ERROR_FILE_NOT_FOUND:
            raise
        return None


def end_running(folder, patience=20):
    """Ask the running copy to quit, and wait until it is gone. False if it still runs."""
    name = event_name(folder)
    asked = False
    try:
        for _ in range(patience * 10):
            leave = open_event(name + "-quit")
            if leave is None:
                # Copies up to 0.3.0-dev.6 only have the other event.
                return open_event(name) is None
            if not asked:
                win32event.SetEvent(leave)
                asked = True
            leave.Close()
            time.sleep(0.1)
    except pywintypes.error:
        # The running copy was started as administrator.
        return False
    return False


class Instance:
    """Windows frees the name with the process, so a crash never leaves a stale lock."""

    def __init__(self, folder):
        name = event_name(folder)
        self.signal = self.leave = None
        try:
            self.signal = win32event.CreateEvent(None, False, False, name)
            self.first = win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS
            if self.first:
                # Python would close it before the program has ended, so leave that to Windows.
                self.leave = win32event.CreateEvent(
                    None, False, False, name + "-quit"
                ).Detach()
        except pywintypes.error as exc:
            if exc.winerror != winerror.ERROR_ACCESS_DENIED:
                raise
            # The running copy was started as administrator.
            self.first = False

    def show_first(self):
        """Ask the running copy to open its window. False if it cannot be reached."""
        if self.signal is None:
            return False
        # Windows otherwise only flashes the taskbar button of the running copy.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        win32event.SetEvent(self.signal)
        return True

    def requested(self):
        """What another start of the program wants from this one: "quit", "show" or nothing."""
        for event, wish in ((self.leave, "quit"), (self.signal, "show")):
            if (
                event is not None
                and win32event.WaitForSingleObject(event, 0) == win32con.WAIT_OBJECT_0
            ):
                return wish
        return ""

    def close(self):
        """Let a new copy start. The other event stays until this one has ended."""
        if self.signal is not None:
            self.signal.Close()
            self.signal = None
