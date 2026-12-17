"""Windows tray and pairing window. No control endpoints for host administration."""

import ctypes
import logging
import os
import shutil
import threading
import time
import tkinter as tk
import webbrowser
from logging.handlers import RotatingFileHandler
from tkinter import messagebox, ttk

import pystray
import qrcode
from PIL import Image, ImageTk

from .host import (
    LOCAL,
    addresses,
    choose_connection,
    create_server,
    remember_connection,
    saved_connection,
)
from .store import DATA, ROOT, Store

BG, PANEL, FG, MUTED, MINT = "#08151c", "#142a33", "#f3fafa", "#abc5ce", "#5af0ce"
log = logging.getLogger(__name__)


class Panel:
    def __init__(self, root, resume_ip=None, adapter=None):
        self.root = root
        self.store = Store()
        self.server = self.thread = self.ca = None
        self.networks = addresses()
        self.target, self.ip = choose_connection(
            self.store.folder, self.networks, resume_ip, adapter
        )
        self.next_scan = time.monotonic() + 5
        self.url = ""
        root.title("H.A.L.O.   ·   MT Studio")
        root.configure(bg=BG, padx=22, pady=16)
        root.resizable(False, False)
        root.iconbitmap(str(ROOT / "dist" / "halo.ico"))

        def label(txt, size=10, fg=FG, where=root):
            return tk.Label(
                where, text=txt, bg=BG, fg=fg, font=("Segoe UI", size), anchor="w"
            )

        def button(where, txt, fn, primary=False):
            return tk.Button(
                where,
                text=txt,
                command=fn,
                relief="flat",
                bd=0,
                padx=12,
                pady=7,
                font=("Segoe UI Semibold", 10),
                fg=BG if primary else FG,
                bg=MINT if primary else PANEL,
                activebackground=MINT,
                cursor="hand2",
            )

        label("H.A.L.O.   /   Windows agent", 16, MINT).pack(fill="x")
        label("Connection", 10, MUTED).pack(fill="x", pady=(12, 4))
        line = tk.Frame(root, bg=BG)
        line.pack(fill="x")
        self.network = ttk.Combobox(
            line, state="readonly", values=list(self.networks), width=40
        )
        self.network.set(self.target)
        self.network.pack(side="left", expand=True, fill="x", ipady=4)
        button(line, "Connect", self.connect, True).pack(side="right", padx=(8, 0))
        self.remember = tk.BooleanVar(
            value=saved_connection(self.store.folder)[0] != LOCAL
        )
        tk.Checkbutton(
            root,
            text="Remember this connection when I press Connect",
            variable=self.remember,
            bg=BG,
            fg=FG,
            activebackground=BG,
            activeforeground=MINT,
            selectcolor=PANEL,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 0))
        self.status = label("Starting…", 11)
        self.status.pack(fill="x", pady=(8, 0))
        self.help = label("", 9, MUTED)
        self.help.pack(fill="x")
        middle = tk.Frame(root, bg=BG)
        middle.pack(fill="x", pady=12)
        self.qr = tk.Label(middle, bg=BG)
        self.qr.pack(side="right", padx=(16, 0))
        left = tk.Frame(middle, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        self.code = label("", 22, MINT, left)
        self.code.pack(fill="x")
        self.expiry = label("Choose access and create a code", 9, MUTED, left)
        self.expiry.pack(fill="x", pady=(0, 6))
        self.pairbtn = button(left, "New pairing code", self.issue, True)
        self.pairbtn.pack(anchor="w")
        label("Access for the next device   ·   Monitoring included", 10, MUTED).pack(
            fill="x"
        )
        self.grants = {}
        grid = tk.Frame(root, bg=BG)
        grid.pack(fill="x", pady=(4, 10))
        for i, (key, txt) in enumerate(
            [
                ("control", "PC controls & apps"),
                ("power", "Sleep, restart & off"),
                ("share", "Files, clipboard & screenshots"),
                ("integrations", "Connected services"),
            ]
        ):
            self.grants[key] = tk.BooleanVar(value=i == 0)
            tk.Checkbutton(
                grid,
                text=txt,
                bg=BG,
                fg=FG,
                activebackground=BG,
                activeforeground=MINT,
                selectcolor=PANEL,
                variable=self.grants[key],
                font=("Segoe UI", 10),
                command=self.cancel_code,
            ).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 8))
        row = tk.Frame(root, bg=BG)
        row.pack(fill="x")
        self.openbtn = button(row, "Open dashboard", lambda: webbrowser.open(self.url))
        self.openbtn.pack(side="left")
        self.exportbtn = button(row, "Export certificate", self.export)
        self.exportbtn.pack(side="left", padx=8)
        button(row, "Data folder", lambda: os.startfile(DATA)).pack(side="left")
        label("Paired devices", 10, MUTED).pack(fill="x", pady=(12, 4))
        self.devices = tk.Listbox(
            root,
            height=4,
            bg=PANEL,
            fg=FG,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
            selectbackground=MINT,
            selectforeground=BG,
        )
        self.devices.pack(fill="x")
        self.rows = []
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", pady=(10, 0))
        button(foot, "Revoke selected", self.revoke).pack(side="left")
        button(foot, "Hide to tray", root.withdraw).pack(side="left", padx=8)
        button(foot, "Stop & quit", self.quit).pack(side="right")
        root.protocol("WM_DELETE_WINDOW", root.withdraw)
        self.tray = pystray.Icon(
            "HALO",
            Image.open(ROOT / "dist" / "icon-192.png"),
            "H.A.L.O.",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "Open H.A.L.O.", lambda: root.after(0, self.show), default=True
                ),
                pystray.MenuItem("Stop & quit", lambda: root.after(0, self.quit)),
            ),
        )
        self.tray.run_detached()
        self.start()
        self.tick()

    def show(self):
        self.root.deiconify()
        self.root.lift()

    def cancel_code(self):
        with self.store.lock:
            self.store.pending = None

    def issue(self):
        if self.server and self.server.started and self.thread.is_alive():
            self.store.issue([key for key, var in self.grants.items() if var.get()])

    def export(self):
        if self.ca:
            dest = DATA / "HALO-Root.cer"
            shutil.copyfile(self.ca, dest)
            os.startfile(DATA)
            messagebox.showinfo(
                "Phone certificate",
                "Transfer only HALO-Root.cer to your phone via a trusted channel. Install it, enable trust and scan the QR. Never copy the tls folder.",
            )

    def tick(self):
        if time.monotonic() >= self.next_scan:
            self.next_scan = time.monotonic() + 5
            try:
                self.refresh_networks(addresses())
            except OSError:
                log.warning("Network list unavailable")
        rows = self.store.devices()
        if self.rows != rows:
            self.rows = rows
            self.devices.delete(0, "end")
            for row in rows:
                grants = row["grants"].replace('"', "").strip("[]") or "Monitor only"
                self.devices.insert("end", row["name"] + "    ·    " + grants)
        pending = self.store.pending
        seconds = int(pending[1] - time.monotonic()) if pending else 0
        if seconds > 0:
            self.code.configure(text=pending[0][:4] + "  " + pending[0][4:])
            self.expiry.configure(text=f"Single use   ·   {seconds}s remaining")
        else:
            self.code.configure(text="— — — —")
            self.expiry.configure(text="Create a code when ready")
        if self.thread and not self.thread.is_alive():
            self.status.configure(text="Stopped. Check the address and port 8765.")
            self.pairbtn.configure(state="disabled")
            self.openbtn.configure(state="disabled")
        elif self.server and self.server.started:
            self.status.configure(text=self.url)
            live = self.server.config.app.state.live
            active = [
                live.displays[row["id"]] for row in rows if row["id"] in live.displays
            ]
            heading = "H.A.L.O.   ·   MT Studio"
            if active:
                screen, seen = max(active, key=lambda i: i[1])
                if time.monotonic() - seen < 75:
                    orientation = (
                        "Landscape" if screen.width > screen.height else "Portrait"
                    )
                    fit = "Fits" if screen.fits else "Check fit"
                    heading = f"H.A.L.O.  ·  {orientation} {screen.width}×{screen.height}  ·  {fit}"
                    if screen.weather:
                        heading += "  ·  Weather"
            self.root.title(heading)
        self.root.after(600, self.tick)

    def revoke(self):
        if self.devices.curselection():
            self.store.revoke(self.rows[self.devices.curselection()[0]]["id"])

    def refresh_networks(self, available):
        """Follow the chosen adapter only, even when another one takes the same IP."""
        if self.networks != available:
            self.networks = available
            self.network.configure(values=list(available))
        online = available.get(self.target) == self.ip
        if not online and self.server:
            self.stop()
            self.start()
        elif online and not self.server:
            self.start()

    def start(self):
        self.cancel_code()
        if self.networks.get(self.target) != self.ip:
            self.server = self.thread = self.ca = None
            self.url = ""
            self.status.configure(text=f"Waiting for {self.ip}")
            self.help.configure(
                text="Reconnect the same adapter or choose another address."
            )
            self.qr.configure(image="", text="Offline", fg=MUTED, width=14, height=7)
            self.openbtn.configure(state="disabled")
            self.exportbtn.configure(state="disabled")
            self.pairbtn.configure(state="disabled")
            self.root.title("H.A.L.O.   ·   Waiting for network")
            return
        try:
            self.server, self.url, self.ca = create_server(self.store, self.ip)
        except (ValueError, OSError):
            log.exception("Unable to start on selected address")
            self.server = self.thread = self.ca = None
            self.status.configure(text="Address unavailable. Retrying…")
            self.qr.configure(image="", text="Offline", fg=MUTED, width=14, height=7)
            for btn in (self.openbtn, self.exportbtn, self.pairbtn):
                btn.configure(state="disabled")
            return
        self.pairbtn.configure(state="normal")
        self.exportbtn.configure(state="normal" if self.ca else "disabled")
        self.openbtn.configure(state="disabled" if self.ca else "normal")
        self.help.configure(
            text="Export and trust the certificate before scanning the phone link."
            if self.ca
            else "For a phone, select your trusted LAN or VPN address above."
        )
        if self.ca:
            image = (
                qrcode.make(self.url)
                .convert("RGB")
                .resize((144, 144), Image.Resampling.NEAREST)
            )
        else:
            image = Image.open(ROOT / "dist" / "icon-192.png").resize((144, 144))
        self.image = ImageTk.PhotoImage(image)
        self.qr.configure(image=self.image, text="", width=0, height=0)
        self.status.configure(text="Starting…")
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

    def connect(self):
        label = self.network.get()
        available = addresses()
        if label not in available:
            self.refresh_networks(available)
            messagebox.showinfo("Connection", "Choose an active address from the list.")
            return
        if label != LOCAL and not messagebox.askokcancel(
            "Phone access",
            "Allow paired devices on this trusted LAN or VPN? A new address requires a new certificate and pairing."
            + (
                " This adapter and address will also be used at startup."
                if self.remember.get()
                else ""
            ),
        ):
            return
        self.stop()
        self.networks = available
        self.network.configure(values=list(available))
        self.target, self.ip = label, available[label]
        self.start()
        if self.server:
            try:
                remember_connection(
                    self.store.folder, label if self.remember.get() else LOCAL, self.ip
                )
                if label == LOCAL:
                    self.remember.set(False)
            except OSError:
                messagebox.showwarning(
                    "Connection", "Could not save the startup preference."
                )

    def stop(self):
        if self.server:
            self.server.should_exit = True
            self.thread.join(5)

    def quit(self):
        self.tray.stop()
        self.stop()
        self.root.destroy()


def main(resume_ip=None, adapter=None):
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        handlers=[
            RotatingFileHandler(
                DATA / "agent.log", maxBytes=1_048_576, backupCount=2, encoding="utf-8"
            )
        ],
        level=logging.WARNING,
    )
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    try:
        Panel(root, resume_ip, adapter)
        root.mainloop()
    except Exception as exc:
        log.exception("Desktop startup failed")
        messagebox.showerror("H.A.L.O.", str(exc))


if __name__ == "__main__":
    main()
