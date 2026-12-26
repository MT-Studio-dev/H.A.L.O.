"""Takes docs/images/windows.png: the real Windows app with invented data. See pictures.mjs."""

import ctypes
import os
import sys
import tempfile
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

import win32gui
import win32ui
from PIL import Image, ImageDraw

SCALE = 1.5
HOME, NAME = "192.168.1.20", "halo-1234abcd.local"


def picture(window):
    """What Windows draws, without the invisible border around it and with round corners."""
    handle, seen = int(window.frame(), 16), wintypes.RECT()
    left, top, right, bottom = win32gui.GetWindowRect(handle)
    size = right - left, bottom - top
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        handle, 9, ctypes.byref(seen), ctypes.sizeof(seen)
    )
    screen = win32gui.GetWindowDC(handle)
    source, bitmap = win32ui.CreateDCFromHandle(screen), win32ui.CreateBitmap()
    memory = source.CreateCompatibleDC()
    bitmap.CreateCompatibleBitmap(source, *size)
    memory.SelectObject(bitmap)
    ctypes.windll.user32.PrintWindow(handle, memory.GetSafeHdc(), 2)
    pixels = bitmap.GetBitmapBits(True)
    shot = Image.frombuffer("RGB", size, pixels, "raw", "BGRX", 0, 1).crop(
        (seen.left - left, seen.top - top, seen.right - left, seen.bottom - top)
    )
    mask = Image.new("L", (4 * shot.width, 4 * shot.height))
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, mask.width - 1, mask.height - 1), 32 * SCALE, fill=255
    )
    shot.putalpha(mask.resize(shot.size, Image.Resampling.LANCZOS))
    return shot


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    os.environ["HALO_DATA"] = folder
    sys.path.insert(0, os.getcwd())
    from agent import desktop, firewall
    from agent.host import LOCAL, create_server

    def server(store, _ip, **_options):
        """Runs on this PC only, but the window shows the link of an invented one."""
        real, _, _ = create_server(store, "127.0.0.1", 18971)
        vars(real).update(
            shown=NAME, visits=dict, trouble=lambda: None, discovery_error=False
        )
        return real, f"https://{NAME}:8765", Path(folder, "tls", NAME, "HALO-Root.cer")

    class Tray:
        def __init__(self, *_args, **_options):
            self.run_detached = self.stop = lambda: None

    networks = {LOCAL: "127.0.0.1", f"Wi-Fi    {HOME}": HOME}
    vars(desktop).update(
        addresses=lambda: networks,
        network_keys=lambda: {HOME: "invented:network"},
        home_adapter=lambda _networks: f"Wi-Fi    {HOME}",
        create_server=server,
        listening=lambda _server: True,
        Tray=Tray,
    )
    desktop.messagebox.askokcancel = lambda *_args, **_options: True
    firewall.inspect = lambda *_args: "open"

    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    root.maxsize(4000, 4000)
    root.tk.call("tk", "scaling", 96 * SCALE / 72)
    panel = desktop.Panel(root)

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            root.update()
            time.sleep(0.02)

    access = ["control", "integrations"]
    panel.store.add("Phone on the desk", access)
    panel.store.add("Tablet", [])
    wait(2)
    panel.connect()
    panel.grants["integrations"].set(True)
    wait(3)
    panel.store.pending = "48210736", time.monotonic() + 175, access
    root.geometry("+40+0")  # Windows does not draw what is below the screen.
    wait(2)
    picture(root).save(sys.argv[1])
    panel.quit()
