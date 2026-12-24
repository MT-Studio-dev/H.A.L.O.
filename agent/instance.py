"""Keep one running copy per data folder. A second launch shows the first window."""

import ctypes
import hashlib
import os

import pywintypes
import win32api
import win32con
import win32event
import winerror


class Instance:
    """Windows frees the name with the process, so a crash never leaves a stale lock."""

    def __init__(self, folder):
        path = os.path.normcase(os.path.abspath(folder))
        name = "Local\\HALO-" + hashlib.sha256(path.encode()).hexdigest()[:24]
        self.signal = None
        try:
            self.signal = win32event.CreateEvent(None, False, False, name)
            self.first = win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS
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
        return (
            self.signal is not None
            and win32event.WaitForSingleObject(self.signal, 0) == win32con.WAIT_OBJECT_0
        )

    def close(self):
        if self.signal is not None:
            self.signal.Close()
            self.signal = None
