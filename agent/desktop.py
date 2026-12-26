"""Windows tray and pairing window. No control endpoints for host administration."""

import contextlib
import ctypes
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
import tkinter as tk
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import filedialog, font, messagebox, simpledialog, ttk

import psutil
import pystray
import pywintypes
import qrcode
import win32api
import win32con
from PIL import Image, ImageTk

from . import VERSION
from .asus_fans import AsusFans
from .device_editor import DeviceForm
from .discovery import current_address, home_adapter, network_keys
from .firewall import MDNS, TCP, UDP, FirewallCheck, allow, fix_command
from .frameview import HELPER
from .host import (
    LOCAL,
    PORT,
    addresses,
    choose_connection,
    create_server,
    listening,
    other_networks,
    port_in_use,
    port_owner,
    preference,
    remember_connection,
)
from .instance import Instance
from .pc_editor import PcEditor
from .phone_setup import (
    SETUP_PORT,
    TAILSCALE,
    CertificateDownload,
    saved_serve,
    serve_origin,
)
from .store import DATA, ROOT, SESSION_SECONDS, WATCH, Store
from .windows import outside
from .workspace import workspace_settings

BG, PANEL, FG, MUTED, MINT = "#08151c", "#142a33", "#f3fafa", "#abc5ce", "#5af0ce"
WARN = "#ffce73"
LID = "/name Microsoft.PowerOptions /page pageGlobalSettings"
NOTE_CLICKED = 0x405  # NIN_BALLOONUSERCLICK
MAY_END, ENDS = 0x11, 0x16  # WM_QUERYENDSESSION and WM_ENDSESSION
TITLE = f"H.A.L.O. {VERSION}   ·   MT Studio"
log = logging.getLogger(__name__)
diary = logging.getLogger("agent.connection")
ACCESS = {
    "control": "PC controls & apps",
    "power": "Sleep, restart & off",
    "share": "Files, clipboard & screenshots",
    "integrations": "Connected services",
}


def work_area(window):
    """The screen of this window without the taskbar: left, top, right and bottom."""
    screen = win32api.MonitorFromWindow(
        window.winfo_id(), win32con.MONITOR_DEFAULTTONEAREST
    )
    return win32api.GetMonitorInfo(screen)["Work"]


def fit_text(root):
    """Make the text smaller where a window would reach below the taskbar.

    Measured with its longest hint, the main window needs 185 pixels and 445 for each unit of
    scale. The title bar needs 30 more. The dialogs fit on a 4K laptop up to 3.8.
    """
    _, top, _, bottom = work_area(root)
    scale = float(root.tk.call("tk", "scaling"))
    fits = min((bottom - top - 30 * scale - 185) / 445, 3.8)
    root.tk.call("tk", "scaling", min(scale, fits))
    # Tk gives each row of a list 20 pixels, which cuts the letters from 150 % on.
    line = font.nametofont("TkDefaultFont", root).metrics("linespace")
    ttk.Style(root).configure("Treeview", rowheight=line + 5)


def open_in_windows(target, **how):
    """Open a folder, a page or a part of Windows."""
    with outside():
        os.startfile(target, **how)


def stay_on_screen(event):
    """Windows places a new window without looking at its height, and hints make it grow."""
    window = event.widget
    if getattr(window, "known_height", 0) == event.height:
        return  # It was only moved, and that is up to the user.
    window.known_height = event.height
    _, top, _, bottom = work_area(window)
    hidden = window.winfo_rooty() + event.height + 12 - bottom
    if hidden > 0:
        window.geometry(f"+{window.winfo_x()}+{max(top, window.winfo_y() - hidden)}")


class Tray(pystray.Icon):
    """A click on a notification opens the window, like one on the icon."""

    def __init__(self, *args, leave=lambda: None, **kwargs):
        super().__init__(*args, **kwargs)
        # pystray answers 0 to everything it does not know. Here that means no, and Windows
        # then stops the shutdown and names H.A.L.O. as the reason.
        self._message_handlers[MAY_END] = lambda *_: 1
        self._message_handlers[ENDS] = lambda sure, _: sure and leave()

    def _on_notify(self, wparam, lparam):
        if lparam == NOTE_CLICKED:
            self()
        super()._on_notify(wparam, lparam)


class ServiceEditor(tk.Toplevel):
    """PC-only workspace configuration. Never expose endpoint URLs to a display."""

    def __init__(self, panel):
        super().__init__(panel.root)
        self.panel = panel
        self.services = dict(panel.store.cfg.get("services") or {})
        self.selected = None
        self.title("H.A.L.O.  ·  Connected services")
        self.configure(bg=BG, padx=20, pady=15)
        self.transient(panel.root)
        self.resizable(False, False)
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, pady=(0, 7))
        canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        tabs = ttk.Notebook(canvas)
        canvas.create_window(0, 0, anchor="nw", window=tabs)

        def resize(_event=None):
            width, height = tabs.winfo_reqwidth(), tabs.winfo_reqheight()
            limit = max(280, self.winfo_screenheight() - 300)
            canvas.configure(
                width=width,
                height=min(height, limit),
                scrollregion=(0, 0, width, height),
            )
            if height > limit:
                scroll.pack(side="right", fill="y")
            else:
                scroll.pack_forget()

        tabs.bind("<Configure>", resize)
        self.bind(
            "<MouseWheel>",
            lambda e: (
                canvas.yview_scroll(-int(e.delta / 120), "units")
                if scroll.winfo_ismapped()
                and not isinstance(e.widget, (tk.Text, ttk.Treeview))
                else None
            ),
        )

        page = tk.Frame(tabs, bg=BG, padx=10, pady=10)
        agenda = tk.Frame(tabs, bg=BG, padx=10, pady=10)
        tabs.add(page, text="  Services  ")
        tabs.add(agenda, text="  Calendar  ")

        def caption(text, color=MUTED, size=10, parent=page):
            widget = tk.Label(
                parent,
                text=text,
                fg=color,
                bg=BG,
                justify="left",
                anchor="w",
                wraplength=466,
                font=("Segoe UI", size),
            )
            widget.pack(fill="x", pady=(0, 5))
            return widget

        def entry():
            value = tk.Entry(
                page,
                width=51,
                bg=PANEL,
                fg=FG,
                relief="flat",
                insertbackground=MINT,
                font=("Segoe UI", 11),
            )
            value.pack(fill="x", ipady=5, pady=(0, 8))
            return value

        def action(row, label, fn, primary=False):
            tk.Button(
                row,
                text=label,
                command=fn,
                bg=MINT if primary else PANEL,
                fg=BG if primary else FG,
                relief="flat",
                padx=11,
                pady=5,
                font=("Segoe UI Semibold", 10),
            ).pack(side="left", padx=(0, 7))

        caption("Connected services", MINT, 15)
        caption(
            "Use trusted, read-only health URLs. Phones with Connected services access see names, response codes and timing. Keep passwords out of URLs."
        )
        self.checks = ttk.Treeview(
            page,
            columns=("name", "result"),
            show="headings",
            height=4,
            selectmode="browse",
        )
        for key, title, width in [
            ("name", "Service", 265),
            ("result", "Last check", 180),
        ]:
            self.checks.heading(key, text=title, anchor="w")
            self.checks.column(key, width=width, anchor="w")
        self.checks.pack(fill="x", pady=(4, 8))
        self.checks.bind("<<TreeviewSelect>>", self.load)
        caption("Service name")
        self.name = entry()
        caption("Health URL   ·   Example   http://127.0.0.1:8080/health")
        self.url = entry()
        buttons = tk.Frame(page, bg=BG)
        buttons.pack(fill="x", pady=(0, 12))
        action(buttons, "Add or update", self.apply)
        action(buttons, "New", self.clear)
        action(buttons, "Remove", self.remove)
        caption("GitHub repository   ·   owner/repository")
        self.repo = entry()
        self.repo.insert(0, panel.store.cfg.get("github") or "")
        self.git = caption("")
        caption("Calendar on this PC", MINT, 15, agenda)
        caption(
            "Show the next 14 days from a local iCalendar export. Devices with Connected services access will see busy times. Entries are read only.",
            parent=agenda,
        )
        self.calendar = panel.store.cfg.get("calendar_file") or ""
        self.calendar_name = caption("", FG, 11, agenda)
        controls = tk.Frame(agenda, bg=BG)
        controls.pack(fill="x", pady=(6, 12))
        action(controls, "Choose .ics file…", self.choose_calendar, True)
        action(controls, "Remove calendar", lambda: self.set_calendar(""))
        self.titles = tk.BooleanVar(
            self, value=panel.store.cfg.get("calendar_titles") is True
        )
        tk.Checkbutton(
            agenda,
            text="Show public event titles",
            variable=self.titles,
            fg=FG,
            bg=BG,
            selectcolor=PANEL,
            activebackground=BG,
            activeforeground=MINT,
            font=("Segoe UI", 11),
        ).pack(anchor="w", pady=(0, 10))
        caption(
            "Private and confidential events always appear as Busy. Locations, descriptions, links and attendees stay on this PC. Save to apply calendar settings.",
            parent=agenda,
        )
        self.agenda_status = caption("", MINT, 10, agenda)
        colors = (BG, PANEL, FG, MUTED, MINT)
        self.broker = DeviceForm(tabs, panel.store.cfg, "mqtt", colors)
        self.home = DeviceForm(tabs, panel.store.cfg, "home_assistant", colors)
        self.tabs = tabs
        tabs.bind("<<NotebookTabChanged>>", lambda _event: canvas.yview_moveto(0))
        self.resize_timer = self.after_idle(resize)
        self.set_calendar(self.calendar)
        self.message = caption(
            "Save to start checking. Leave GitHub blank to disable it.",
            MINT,
            parent=self,
        )
        footer = tk.Frame(self, bg=BG)
        footer.pack(fill="x")
        action(footer, "Save services", self.save, True)
        action(footer, "Cancel", self.destroy)
        self.populate()
        self.refresh()

    def set_calendar(self, filename):
        if filename != self.calendar or not filename:
            self.titles.set(False)
        self.calendar = filename
        self.calendar_name.configure(
            text=Path(filename).name if filename else "No calendar selected"
        )

    def choose_calendar(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Choose a local calendar",
            filetypes=[("iCalendar", "*.ics")],
        )
        if path:
            self.set_calendar(path)

    def populate(self):
        self.checks.delete(*self.checks.get_children())
        for i, name in enumerate(self.services):
            self.checks.insert("", "end", iid=str(i), values=(name, "Waiting"))

    def clear(self):
        self.selected = None
        self.checks.selection_remove(*self.checks.selection())
        for field in (self.name, self.url):
            field.delete(0, "end")

    def load(self, _event):
        rows = self.checks.selection()
        if not rows:
            return
        self.selected = list(self.services)[int(rows[0])]
        for field, value in (
            (self.name, self.selected),
            (self.url, self.services[self.selected]),
        ):
            field.delete(0, "end")
            field.insert(0, value)

    def remove(self):
        if self.selected is None:
            self.message.configure(text="Select a service in the list first.")
            return
        del self.services[self.selected]
        self.clear()
        self.populate()
        self.message.configure(text="Removed from this list. Save to apply.")

    def apply(self):
        proposed = self.services.copy()
        if self.selected is not None:
            proposed.pop(self.selected)
        name = self.name.get().strip()
        if name in proposed:
            self.message.configure(text="Select the existing service to edit it.")
            return False
        proposed[name] = self.url.get()
        try:
            self.services = workspace_settings(proposed, "")["services"]
        except ValueError as exc:
            self.message.configure(text=str(exc))
            return False
        self.clear()
        self.populate()
        self.message.configure(
            text="Ready to save. Changes apply to connected displays."
        )
        return True

    def save(self, *, notify_restart=True):
        if (self.name.get() or self.url.get()) and not self.apply():
            return
        try:
            changes = {}
            for index, form in enumerate((self.broker, self.home), start=2):
                try:
                    changes.update(form.changes())
                except (TypeError, ValueError, RecursionError) as exc:
                    self.tabs.select(index)
                    self.message.configure(text=str(exc))
                    return
            self.panel.store.set_workspace(
                self.services,
                self.repo.get(),
                self.calendar,
                self.titles.get(),
                changes,
            )
        except (OSError, TypeError, ValueError) as exc:
            self.message.configure(text=str(exc))
            return
        if (
            changes
            and notify_restart
            and self.panel.server
            and self.panel.server.started
        ):
            messagebox.showinfo(
                "Device settings saved",
                "The current session still uses the previous device settings. Choose Stop & quit, then reopen H.A.L.O. to apply the new ones.",
                parent=self,
            )
        self.destroy()

    def refresh(self):
        server = self.panel.server
        live = server.config.app.state.live if server and server.started else None
        data = live.links.data if live else {}
        cfg = self.panel.store.cfg
        mqtt = live.links.mqtt if live else None
        home = live.links.home if live else None
        self.broker.status.configure(
            text=(
                f"Current session   ·   {mqtt.status}   ·   {len(mqtt.sensors)} sensors"
                if mqtt
                else "Current session   ·   Off"
            )
        )
        self.home.status.configure(
            text=(
                "Current session   ·   Off"
                if not home
                else home.status
                or f"Current session   ·   {sum(v is not None for v in home.states.values())} of {len(home.states)} entities available"
            )
        )
        for i, (name, url) in enumerate(self.services.items()):
            results = data.get("services", {})
            status = "Waiting"
            if url != (cfg.get("services") or {}).get(name):
                status = "Unsaved"
            elif name in results:
                value = results[name]
                status = f"{value['code']}  ·  {value['ms']} ms" if value else "Offline"
                if value and value.get("status"):
                    status = f"{value['status']}  ·  {value['ms']} ms"
            self.checks.set(str(i), "result", status)
        self.agenda_status.configure(
            text=(
                "Save to apply calendar changes"
                if self.calendar != (cfg.get("calendar_file") or "")
                else "Calendar is off"
                if not self.calendar
                else "Waiting for the agent"
                if "agenda" not in data
                else "Calendar unavailable. Check the file and recurrence rules."
                if data["agenda"] is None
                else f"{len(data['agenda']['events'])} entries in the next 14 days"
                + (
                    f"   ·   {data['agenda']['skipped']} unsupported entries left out"
                    if data["agenda"]["skipped"]
                    else ""
                )
            )
        )
        repo = data.get("github")
        self.git.configure(
            text=(
                f"GitHub   ·   {repo['stars']} stars  ·  {repo['issues']} open"
                if repo
                else "GitHub unavailable"
                if "github" in data
                else "GitHub   ·   Waiting"
                if cfg.get("github")
                else "GitHub is off"
            )
        )
        self.refresh_timer = self.after(1500, self.refresh)

    def destroy(self):
        # Finalize Tcl resources on the Tk thread. A later collection on the
        # network thread can otherwise block while the dialog is closing.
        for timer in (self.resize_timer, self.refresh_timer):
            self.after_cancel(timer)
        super().destroy()
        self.titles = None
        self.broker.enabled = self.broker.tls = self.home.enabled = None


class PermissionEditor(tk.Toplevel):
    """The selection and original grants belong to this dialog, not the list index."""

    def __init__(self, panel, row):
        super().__init__(panel.root)
        self.store = panel.store
        self.row = row
        self.title("H.A.L.O.  ·  Edit permissions")
        self.configure(bg=BG, padx=22, pady=18)
        self.transient(panel.root)
        self.resizable(False, False)
        self.grab_set()
        tk.Label(
            self,
            text=row["name"],
            font=("Segoe UI Semibold", 15),
            fg=MINT,
            bg=BG,
            wraplength=340,
        ).pack(anchor="w")
        stamp = time.strftime("%d %b %Y, %H:%M", time.localtime(row["issued"]))
        tk.Label(
            self,
            text=f"Device {row['id'][-6:].upper()}    ·    Paired {stamp}",
            font=("Segoe UI", 10),
            fg=MUTED,
            bg=BG,
        ).pack(anchor="w", pady=(2, 12))
        selected = json.loads(row["grants"])
        self.grants = {}
        for key, title in ACCESS.items():
            flag = tk.BooleanVar(self, value=key in selected)
            self.grants[key] = flag
            tk.Checkbutton(
                self,
                text=title,
                variable=flag,
                bg=BG,
                fg=FG,
                selectcolor=PANEL,
                activebackground=BG,
                activeforeground=MINT,
                font=("Segoe UI", 11),
            ).pack(anchor="w", pady=3)
        tk.Label(
            self,
            text="Monitoring stays on. Clear all boxes for a display that can only monitor this PC.",
            wraplength=330,
            justify="left",
            font=("Segoe UI", 10),
            fg=MUTED,
            bg=BG,
        ).pack(anchor="w", pady=(10, 18))
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x")
        self.save_button = tk.Button(
            bar,
            text="Save permissions",
            command=self.save,
            relief="flat",
            bg=MINT,
            fg=BG,
            padx=12,
            pady=8,
            font=("Segoe UI Semibold", 10),
        )
        self.save_button.pack(side="right")
        tk.Button(
            bar,
            text="Cancel",
            command=self.destroy,
            relief="flat",
            bg=PANEL,
            fg=FG,
            padx=12,
            pady=8,
            font=("Segoe UI", 10),
        ).pack(side="left")
        self.bind("<Escape>", lambda _event: self.destroy())

    def save(self):
        keys = [key for key, var in self.grants.items() if var.get()]
        if keys != json.loads(self.row["grants"]):
            try:
                if not self.store.update_grants(
                    self.row["id"], keys, self.row["grants"]
                ):
                    messagebox.showwarning(
                        "Permissions",
                        "This pairing changed, expired or was removed. Select the device again.",
                        parent=self,
                    )
                    self.destroy()
                    return
            except sqlite3.Error:
                messagebox.showerror(
                    "Permissions",
                    "Check the pairing list and retry the change.",
                    parent=self,
                )
                return
        self.destroy()

    def destroy(self):
        super().destroy()
        self.grants.clear()


FIREWALL = {
    "missing": "Windows Firewall does not yet let this copy of HALO.exe receive everything a phone needs.",
    "blocked": "Windows Firewall is blocking this copy of HALO.exe, so phones cannot reach it. If Windows is asking about it right now, choose Allow there.",
    "shields": "Windows is set to block all incoming connections, so phones cannot reach this PC.",
}


class FirewallHelp(tk.Toplevel):
    """Explain the exact access needed. Nothing changes unless the user confirms it."""

    def __init__(self, parent, state):
        super().__init__(parent)
        self.title("H.A.L.O.  ·  Windows Firewall")
        self.transient(parent)
        self.configure(bg=BG, padx=22, pady=16)
        self.resizable(False, False)
        self.bind("<Escape>", lambda _event: self.destroy())

        def label(text, size=10, color=FG):
            item = tk.Label(
                self,
                text=text,
                bg=BG,
                fg=color,
                font=("Segoe UI", size),
                wraplength=430,
                justify="left",
                anchor="w",
            )
            item.pack(fill="x", pady=4)
            return item

        def button(text, fn):
            item = tk.Button(
                self,
                text=text,
                command=fn,
                bg=PANEL,
                fg=FG,
                relief="flat",
                padx=12,
                pady=7,
            )
            item.pack(anchor="w", pady=(2, 8))
            return item

        label("Let your phone reach this PC", 14, MINT)
        label(FIREWALL[state], color=WARN)
        self.buttons = []
        if state == "shields":
            label(
                "Open this network under Firewall & network protection and clear Blocks all incoming connections."
            )
            self.buttons.append(
                button(
                    "Open Windows Security",
                    lambda: open_in_windows("windowsdefender://network"),
                )
            )
        else:
            label(
                "Press Allow phones and answer Yes when Windows asks about PowerShell. That adds one rule: only this copy of HALO.exe may receive data, and only from devices in your own local network. It replaces older rules for this copy."
            )
            self.buttons.append(button("Allow phones", self.allow))
            label(
                "You can also read the command and run it yourself in PowerShell as administrator.",
                color=MUTED,
            )
            self.buttons.append(button("Copy command", self.copy))
        self.note = label(
            "This needs administrator rights, once. The warning clears within a few seconds of the fix. If you move HALO.exe to another folder, allow it again.",
            9,
            MUTED,
        )

    def allow(self):
        try:
            allow()
            text, color = (
                "Windows adds the rule now. This can take half a minute.",
                MINT,
            )
        except (OSError, pywintypes.error):
            text, color = "Windows did not allow it. Nothing was changed.", WARN
        self.note.configure(text=text, fg=color)

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(fix_command())
        self.buttons[-1].configure(text="Copied")


def slept():
    """How long this PC has been asleep since Windows started, in seconds."""
    awake = ctypes.c_ulonglong()
    ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(awake))
    return time.monotonic() - awake.value / 1e7


def hold_awake(on):
    """Stop Windows from sleeping by itself. The screen may still turn off.

    Windows drops this request together with the thread that made it.
    """
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


class PhoneSetup(tk.Toplevel):
    """Keep the certificate listener scoped to an explicit, temporary dialog."""

    def __init__(self, panel):
        super().__init__(panel.root)
        self.download = None
        self.panel = panel
        self.title("H.A.L.O.  ·  Set up phone")
        self.transient(panel.root)
        self.configure(bg=BG, padx=22, pady=16)
        self.resizable(False, False)
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())

        # Two columns keep the buttons on screen on a scaled laptop display.
        scan = tk.Frame(self, bg=BG)
        scan.pack(side="left", anchor="n")
        trust = tk.Frame(self, bg=BG)
        trust.pack(side="left", anchor="n", fill="y", padx=(28, 0))

        def label(column, text, size=10, color=FG, font="Segoe UI"):
            item = tk.Label(
                column,
                text=text,
                bg=BG,
                fg=color,
                font=(font, size),
                wraplength=410,
                justify="left",
                anchor="w",
            )
            item.pack(fill="x", pady=4)
            return item

        label(scan, "1   Scan to get the certificate", 14, MINT, "Segoe UI Semibold")
        self.tip = label(scan, "", 10, MUTED)
        self.qr = tk.Label(scan, bg=BG)
        self.qr.pack(pady=6)
        self.timer = label(scan, "", 10, MINT)
        self.progress = label(scan, "", 10, MUTED)
        label(
            trust,
            "Compare the name and SHA-256 fingerprint below with the certificate on your phone. Never bypass a browser warning.",
        )
        self.fingerprint = label(trust, "", 10, MUTED, "Consolas")
        label(
            trust, "2   Enable trust, then open the dock", 13, MINT, "Segoe UI Semibold"
        )
        label(
            trust,
            "iPhone   In Settings tap Profile Downloaded within 8 minutes, compare it and install it. Then turn on trust in General → About → Certificate Trust Settings.",
        )
        label(
            trust,
            "Android   Search Settings for CA certificate, choose Install anyway and pick the downloaded file, not as a Wi-Fi certificate. Then compare it under Trusted credentials → User, on Samsung phones View security certificates → User.",
        )
        label(
            trust,
            "Close this window. Scan the dock QR and use New pairing code.",
            10,
            MUTED,
        )
        controls = tk.Frame(trust, bg=BG)
        controls.pack(side="bottom", fill="x", pady=(8, 0))
        self.retry = tk.Button(
            controls,
            text="Refresh QR",
            command=lambda: self.start(self.previous),
            bg=PANEL,
            fg=FG,
            relief="flat",
            padx=12,
            pady=7,
        )
        self.retry.pack(side="left")
        old = panel.store.folder / "tls" / panel.ip
        previous = (
            old
            if old != panel.ca.parent
            and all((old / name).is_file() for name in ("server.pem", "private.key"))
            else None
        )
        if previous:
            tk.Button(
                controls,
                text="New phone",
                command=lambda: self.start(None),
                bg=PANEL,
                fg=FG,
                relief="flat",
                padx=12,
                pady=7,
            ).pack(side="left", padx=10)
        tk.Button(
            controls,
            text="Close",
            command=self.destroy,
            bg=MINT,
            fg=BG,
            relief="flat",
            padx=14,
            pady=7,
        ).pack(side="right")
        self.start(previous)
        self.tick()

    def start(self, previous):
        if self.download:
            self.download.close()
        self.download = None
        self.reached = False
        self.previous = previous
        self.qr.configure(image="")
        try:
            self.download = CertificateDownload(self.panel.ip, self.panel.ca, previous)
        except (OSError, ValueError):
            self.timer.configure(
                text="Could not start the download. Check the adapter and retry."
            )
            return
        self.tip.configure(
            text=(
                "For a phone that already trusts this PC’s old IP certificate. Choose New phone for first-time setup."
                if previous
                else "First-time setup on trusted Wi-Fi only. This temporary HTTP link serves just the public certificate."
            )
        )
        self.image = ImageTk.PhotoImage(
            qrcode.make(self.download.url)
            .convert("RGB")
            .resize((212, 212), Image.Resampling.NEAREST)
        )
        self.qr.configure(image=self.image)
        sha = self.download.fingerprint
        self.fingerprint.configure(
            text=f"{self.panel.ca.parent.name}\n{sha[:32]}\n{sha[32:]}"
        )

    def show_progress(self):
        wrong_browser = self.download and self.download.wrong_browser
        if self.download and self.download.reached:
            self.reached = self.download.reached
        if self.reached or wrong_browser:
            self.panel.phone_reached = self.reached or wrong_browser
        if self.reached:
            text, color = (
                "Your phone has the certificate. Finish step 2, then scan the dock QR. If iPhone Settings shows no profile, open the link in Safari.",
                MINT,
            )
        elif wrong_browser:
            text, color = (
                "Your iPhone opened the link in another browser. Copy the address it shows into Safari.",
                WARN,
            )
        elif self.panel.firewall_problem():
            text, color = (
                self.panel.firewall_problem()
                + " Close this window and choose Fix firewall.",
                WARN,
            )
        else:
            text, color = (
                "Waiting for your phone. On iPhone, open the link in Safari. If it times out, join this PC’s network and switch off any VPN."
                + (
                    " If it shows a certificate warning, choose New phone."
                    if self.previous
                    else ""
                ),
                MUTED,
            )
        self.progress.configure(text=text, fg=color)

    def tick(self):
        self.show_progress()
        if self.download:
            left = int(self.download.expires - time.monotonic())
            if left <= 0 or not self.download.worker.is_alive():
                self.download.close()
                self.download = None
                self.qr.configure(image="")
                self.timer.configure(
                    text="Download closed. Use Refresh QR to try again."
                )
            else:
                self.timer.configure(text=f"Download closes in {left}s")
        self.after(500, self.tick)

    def destroy(self):
        if self.download:
            self.download.close()
            self.download = None
        super().destroy()


class Panel:
    def __init__(self, root, resume_ip=None, adapter=None, instance=None):
        self.root = root
        self.instance = instance
        self.firewall = FirewallCheck()
        self.advice = ""
        self.phone_reached = 0.0  # When a phone last fetched the certificate.
        self.store = Store()
        self.asus = AsusFans()
        self.server = self.thread = self.ca = None
        self.networks = addresses()
        self.target, self.ip = choose_connection(
            self.store.folder, self.networks, resume_ip, adapter
        )
        saved_label, _, saved_key, by_name = preference(self.store.folder)
        self.stable = self.target != LOCAL and (resume_ip is not None or by_name)
        self.network_key = None
        self.unidentified = 0
        if self.target != LOCAL:
            self.network_key = network_keys().get(self.ip) if resume_ip else saved_key
        self.others = [] if resume_ip else other_networks(self.store.folder)
        self.moved = self.woke = False
        # Return to the network chosen with Connect, because an address link needs it.
        self.chosen, self.returned = self.network_key, 0
        self.frames = None
        self.serve = None if resume_ip else saved_serve(self.store.folder)
        self.setup_window = self.firewall_help = None
        self.proof, self.harmless = 0.0, None
        self.problem = ""
        self.follow = tk.BooleanVar(value=self.stable or self.target == LOCAL)
        self.asleep, self.last_view = slept(), time.monotonic()
        self.awake, self.phone_seen = False, float("-inf")
        self.next_scan = self.last_view + 5
        self.waiting, self.told = None, False
        self.port_busy = False
        self.url = ""
        self.sensor_panel = self.pc_window = None
        self.ended = threading.Event()
        root.title(TITLE)
        root.configure(bg=BG, padx=22, pady=16)
        root.resizable(False, False)
        root.iconbitmap(default=str(ROOT / "dist" / "halo.ico"))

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

        heading = tk.Frame(root, bg=BG)
        heading.pack(fill="x")
        label("H.A.L.O.  /  Windows agent", 16, MINT, heading).pack(side="left")
        button(heading, "Services", lambda: ServiceEditor(self)).pack(
            side="right", padx=(8, 0)
        )
        button(heading, "Other PCs", self.show_pcs).pack(side="right")
        label("Connection", 10, MUTED).pack(fill="x", pady=(12, 4))
        line = tk.Frame(root, bg=BG)
        line.pack(fill="x")
        self.network = ttk.Combobox(
            line, state="readonly", values=[*self.networks, TAILSCALE], width=40
        )
        # Until the first phone, suggest the way to the router. Nothing opens before Connect.
        first = not (self.serve or (self.store.folder / "tls").exists())
        hint = home_adapter(self.networks) if first and self.target == LOCAL else None
        self.network.set(TAILSCALE if self.serve else hint or self.target)
        self.network.pack(side="left", expand=True, fill="x", ipady=4)
        button(line, "Connect", self.connect, True).pack(side="right", padx=(8, 0))
        self.remember = tk.BooleanVar(
            value=first or saved_label != LOCAL or bool(self.serve)
        )
        self.stay = tk.BooleanVar(value=self.store.cfg.get("stay_awake") is True)
        boxes = tk.Frame(root, bg=BG)
        boxes.pack(fill="x")
        for text, variable, save, place in (
            (
                "Stable phone link (.local) · Keep pairing when IP changes",
                self.follow,
                "",
                {"row": 0, "columnspan": 2},
            ),
            (
                "Remember this connection at startup",
                self.remember,
                "",
                {"row": 1},
            ),
            (
                "Keep PC awake for the dock",
                self.stay,
                self.save_stay,
                {"row": 1, "column": 1, "padx": (10, 0)},
            ),
        ):
            tk.Checkbutton(
                boxes,
                text=text,
                variable=variable,
                command=save,
                bg=BG,
                fg=FG,
                activebackground=BG,
                activeforeground=MINT,
                selectcolor=PANEL,
                font=("Segoe UI", 10),
            ).grid(sticky="w", pady=(4, 0), **place)
        self.status = label("Starting…", 11)
        self.status.pack(fill="x", pady=(8, 0))
        self.help = label("", 9, MUTED)
        self.help.configure(wraplength=530, justify="left")
        self.help.pack(fill="x")
        self.fixbtn = button(root, "Fix firewall…", self.fix_firewall)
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
        for i, (key, txt) in enumerate(ACCESS.items()):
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
        self.openbtn = button(row, "Open dashboard", self.open_or_setup, True)
        self.openbtn.pack(side="left")
        self.exportbtn = button(row, "Export certificate", self.export)
        self.exportbtn.pack(side="left", padx=8)
        button(row, "Data folder", lambda: open_in_windows(DATA)).pack(side="left")
        devices_line = tk.Frame(root, bg=BG)
        devices_line.pack(fill="x", pady=(8, 4))
        label("Paired devices", 10, MUTED, devices_line).pack(side="left")
        button(devices_line, "Sensors", self.show_sensors).pack(side="right")
        button(devices_line, "Edit permissions", self.edit_permissions, True).pack(
            side="right", padx=8
        )
        self.devices = tk.Listbox(
            root,
            exportselection=False,
            height=3,
            bg=PANEL,
            fg=FG,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
            selectbackground=MINT,
            selectforeground=BG,
        )
        self.devices.pack(fill="x")
        self.devices.bind("<Double-Button-1>", lambda _event: self.edit_permissions())
        self.devices.bind("<Return>", lambda _event: self.edit_permissions())
        self.rows = []
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", pady=(10, 0))
        button(foot, "Revoke selected", self.revoke).pack(side="left")
        button(foot, "Hide to tray", root.withdraw).pack(side="left", padx=8)
        button(foot, "Stop & quit", self.quit).pack(side="right")
        root.protocol("WM_DELETE_WINDOW", self.hide)
        self.tray = Tray(
            "HALO",
            Image.open(ROOT / "dist" / "icon-192.png"),
            "H.A.L.O.",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "Open H.A.L.O.", lambda: root.after(0, self.show), default=True
                ),
                pystray.MenuItem("Stop & quit", lambda: root.after(0, self.quit)),
            ),
            leave=self.end_session,
        )
        self.tray.run_detached()
        self.find_address()
        self.start()
        self.tick_timer = None
        self.tick_error = ""
        root.bind("<Destroy>", self.release_window, add="+")
        self.tick()

    def release_window(self, event):
        if event.widget is not self.root:
            return
        if self.tick_timer is not None:
            self.root.after_cancel(self.tick_timer)
        self.remember = self.follow = self.stay = None
        self.grants.clear()

    def show_pcs(self):
        if self.pc_window and self.pc_window.winfo_exists():
            self.pc_window.lift()
        else:
            self.pc_window = PcEditor(self, (BG, PANEL, FG, MUTED, MINT))

    def show_sensors(self):
        if self.sensor_panel and self.sensor_panel.winfo_exists():
            self.sensor_panel.lift()
            return
        panel = self.sensor_panel = tk.Toplevel(self.root)
        panel.title("H.A.L.O.  ·  Sensors")
        panel.configure(bg=BG, padx=20, pady=18)
        panel.resizable(False, False)
        panel.transient(self.root)

        def caption(text, color=FG, size=10):
            item = tk.Label(
                panel,
                text=text,
                fg=color,
                bg=BG,
                wraplength=420,
                justify="left",
                anchor="w",
                font=("Segoe UI", size),
            )
            item.pack(fill="x", pady=(0, 8))
            return item

        caption("Hardware readings", MINT, 15)
        lines = caption("Waiting for PC readings…")
        source = caption("", MUTED)

        def fan_reader():
            if self.asus.memory is not None:
                self.asus.close()
            elif messagebox.askokcancel(
                "ASUS fan sensors",
                "Windows may require administrator approval to read ASUS fan RPM. "
                "This starts a separate PowerShell reader for the CPU and GPU fans. "
                "It cannot change fan speeds and stops when you switch it off or quit H.A.L.O. "
                "Some firmware does not provide RPM. Continue?",
                parent=panel,
            ):
                self.asus.start()
            fan_button.configure(
                text="Stop ASUS reader"
                if self.asus.memory is not None
                else "Read ASUS fans…"
            )

        fan_button = tk.Button(
            panel,
            command=fan_reader,
            text="Read ASUS fans…",
            fg=FG,
            bg=PANEL,
            relief="flat",
            padx=12,
            pady=6,
        )
        if self.asus.supported:
            fan_button.pack(anchor="w", pady=(0, 8))
        caption("Live game FPS", MINT, 12)
        frames = HELPER.is_file()
        auto = "Follow foreground app"
        targets = {}
        picker = ttk.Combobox(panel, state="readonly", width=44)
        if frames:
            picker.pack(fill="x", pady=(0, 8))

        def choose_target(_event):
            if self.server and self.server.started:
                frame = self.server.config.app.state.live.frameview
                frame.target = targets.get(picker.get())

        picker.bind("<<ComboboxSelected>>", choose_target)
        enabled = tk.BooleanVar(panel, value=False)
        timer = None

        def release_sensor_window(event):
            nonlocal enabled
            if event.widget is panel:
                if timer is not None:
                    panel.after_cancel(timer)
                enabled = None

        panel.bind("<Destroy>", release_sensor_window, add="+")

        def toggle():
            if self.server and self.server.started:
                self.server.config.app.state.live.frameview.enabled = enabled.get()

        toggle_button = tk.Checkbutton(
            panel,
            text="Use NVIDIA FrameView for this session",
            variable=enabled,
            command=toggle,
            bg=BG,
            fg=FG,
            activebackground=BG,
            activeforeground=MINT,
            selectcolor=PANEL,
            font=("Segoe UI", 10),
        )
        if frames:
            toggle_button.pack(anchor="w", pady=(0, 6))
        caption(
            "Launch a game, then select its running process to keep tracking it in the background. A live PresentMon CSV or FPS JSON file takes priority."
            if frames
            else "Windows does not tell the frame rate of a game. Choose a PresentMon CSV or a JSON file that another program keeps writing.",
            MUTED,
        )
        selection = caption("")
        actions = tk.Frame(panel, bg=BG)
        actions.pack(fill="x")

        def choose(clear=False):
            path = (
                ""
                if clear
                else filedialog.askopenfilename(
                    parent=panel,
                    title="Select live FPS data",
                    filetypes=[("Frame data", "*.csv *.json")],
                )
            )
            if not path and not clear:
                return
            try:
                self.store.set_fps_file(path)
                if self.server:
                    links = self.server.config.app.state.live.links
                    links.fps_status = ""
                    links.hw.pop("fps", None)
            except (ValueError, TypeError, OSError):
                messagebox.showerror(
                    "Frame data",
                    "Could not save that file. Check your selection and config.json.",
                    parent=panel,
                )

        for text, command in (
            ("Choose FPS file", choose),
            ("Clear file", lambda: choose(True)),
            ("Done", panel.destroy),
        ):
            tk.Button(
                actions,
                text=text,
                command=command,
                fg=FG,
                bg=PANEL,
                relief="flat",
                font=("Segoe UI Semibold", 10),
                padx=12,
                pady=6,
            ).pack(side="left", padx=(0, 8))

        def update():
            nonlocal timer
            live = (
                self.server.config.app.state.live
                if self.server and self.server.started
                else None
            )
            values = live.values if live and time.monotonic() - live.stamp < 6 else {}

            def reading(key, unit):
                v = values.get(key)
                return f"{v:g} {unit}" if v is not None else "Unavailable"

            lines.configure(
                text="\n".join(
                    (
                        values.get("gpuName") or "Graphics",
                        "GPU   "
                        + reading("gpuTemp", "°C")
                        + "     ·     "
                        + reading("gpuClock", "MHz"),
                        "CPU   "
                        + reading("cpuTemp", "°C")
                        + "     ·     "
                        + reading("cpuClock", "MHz"),
                        "Fastest fan   " + reading("fanRpm", "RPM"),
                        "PC battery   "
                        + reading("battery", "%")
                        + "     ·     Game   "
                        + reading("fps", "FPS"),
                    )
                )
            )
            frame = live.frameview if live else None
            status = frame.status if frame else "Waiting for agent"
            enabled.set(bool(frame and frame.enabled))
            toggle_button.configure(
                state="normal" if frame and frame.available else "disabled"
            )
            targets.clear()
            targets[auto] = None
            selected = auto
            if frame:
                for target in sorted(frame.rates, key=lambda item: item[1].lower()):
                    targets[f"{target[1]}  ·  {target[0]}"] = target
                if frame.target:
                    pid, name = frame.target
                    selected = f"{name}  ·  {pid}"
                    if selected not in targets:
                        selected += "  ·  waiting"
                        targets[selected] = frame.target
            picker.configure(
                values=list(targets), state="readonly" if enabled.get() else "disabled"
            )
            picker.set(selected)
            notes = [
                f"FrameView   ·   {status}" if frames else "",
                "CPU   ·   "
                + (
                    values.get("cpuTempSource")
                    or (live.links.hint if live else "")
                    or "Windows has no temperature for it. The free LibreHardwareMonitor does."
                ),
                "Fans   ·   "
                + (
                    values.get("fanSource")
                    or "No RPM reported. Check LibreHardwareMonitor or the PC’s fan sensors."
                ),
                "FPS   ·   "
                + (
                    values.get("fpsSource")
                    or ("Waiting for frames" if frames else "No file yet")
                )
                + ("   ·   " + values["fpsApp"] if values.get("fpsApp") else ""),
            ]
            if self.asus.status:
                notes[2] = self.asus.status
            fan_button.configure(
                text="Stop ASUS reader"
                if self.asus.memory is not None
                else "Read ASUS fans…"
            )
            source.configure(text="\n".join(filter(None, notes)))
            file = os.path.basename(self.store.cfg.get("fps_file") or "")
            state = (live.links.fps_status if live else "") or "Waiting"
            selection.configure(
                text=f"{file} · {state}" if file else "No file override"
            )
            timer = panel.after(2000, update)

        update()

    def open_or_setup(self):
        if not self.ca:
            open_in_windows(self.url)
        elif self.server and self.server.started:
            if self.setup_window and self.setup_window.winfo_exists():
                self.setup_window.lift()
            else:
                self.setup_window = PhoneSetup(self)

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        """Phones stay connected without the window. Say so the first time."""
        self.root.withdraw()
        if self.store.cfg.get("knows_tray"):
            return
        self.tray.notify(
            "Phones can still connect. Click the ring next to the clock, or behind the ^ arrow there, "
            "to open it again. Right-click it for Stop & quit.",
            "H.A.L.O. keeps running",
        )
        with contextlib.suppress(OSError, TypeError, ValueError):
            self.store.update_settings({"knows_tray": True})

    def cancel_code(self):
        with self.store.lock:
            self.store.pending = None

    def issue(self):
        if (
            self.server
            and self.server.started
            and self.thread.is_alive()
            and not (self.stable and self.server.discovery_error is True)
        ):
            self.store.issue([key for key, var in self.grants.items() if var.get()])

    def export(self):
        if self.ca:
            dest = self.store.folder / self.ca.name
            shutil.copyfile(self.ca, dest)
            open_in_windows(self.store.folder)
            messagebox.showinfo(
                "Phone certificate",
                f"Transfer only {dest.name} to your phone via a trusted channel. "
                f"Check that the certificate name ends with {self.ca.parent.name}. "
                "Install it, enable trust and scan the QR. Never copy the tls folder.",
            )

    def tick(self):
        wish = self.instance.requested() if self.instance else ""
        if wish == "quit":
            self.quit()
            return
        if wish:
            self.show()
        # One failed update must not stop the codes, network checks or ASUS heartbeat.
        try:
            self.update_view()
            self.tick_error = ""
        except Exception as exc:
            if self.tick_error != repr(exc):
                self.tick_error = repr(exc)
                log.exception("Panel update failed")
        if self.tick_timer is not None:
            self.root.after_cancel(self.tick_timer)
        self.tick_timer = self.root.after(600, self.tick)

    def firewall_problem(self):
        """A phone that got through proves that the reading it met is harmless."""
        if not (self.ca and self.server):
            return ""
        state, arrived = (
            self.firewall.state,
            max(self.server.visits().values(), default=0),
        )
        # It goes back when the visitor turns out to be another PC.
        if arrived != self.proof and state:
            self.proof, self.harmless = arrived, arrived and state
        return "" if state == self.harmless else FIREWALL.get(state, "")

    def phone_problem(self):
        """Name the step that failed: network access, address lookup or certificate."""
        if not (self.ca and self.server):
            return ""
        server = self.server
        trouble, host = server.trouble() or ("", "")
        if trouble:
            what = {
                "bypassed": f"A phone opened {host} past a certificate warning, so its "
                "connection is not protected. ",
                "refused": f"A phone found {host} but does not trust its certificate. ",
                "unfinished": f"A phone or PC found {host} but did not finish connecting. If it "
                "shows a certificate warning: ",
            }[trouble]
            if host == server.shown:
                return what + "Choose Set up phone and do both steps on it."
            return (
                what
                + "Switch to that link with the Stable phone link box and Connect, "
                "then choose Set up phone."
            )
        if self.firewall_problem():
            return self.firewall_problem()
        if (
            self.stable
            and server.visits().get(server.shown, 0) < self.phone_reached
            and not (self.setup_window and self.setup_window.winfo_exists())
        ):
            return (
                "Your phone reached this PC, but has not opened the dock link. iPhone: use "
                "Safari, or allow Chrome under Privacy & Security → Local Network. Android: "
                "allow Nearby devices for Chrome. If it still fails, clear Stable phone link, "
                "press Connect and set up the phone again."
            )
        return ""

    def fix_firewall(self):
        if self.firewall_help and self.firewall_help.winfo_exists():
            self.firewall_help.lift()
        elif self.firewall.state in FIREWALL:
            self.firewall_help = FirewallHelp(self.root, self.firewall.state)

    def check_phone_access(self):
        if self.ca:
            needed = [(TCP, PORT), (TCP, SETUP_PORT)]
            if self.stable:
                needed.append((UDP, MDNS))
            self.firewall.poll(self.ip, needed)
        problem = self.phone_problem()
        if problem != self.problem:
            diary.info("Advice: %s", problem or "none")
            self.problem = problem
        self.help.configure(text=problem or self.advice, fg=WARN if problem else MUTED)
        if self.firewall_problem():
            self.fixbtn.pack(anchor="w", pady=(4, 0), after=self.help)
        else:
            self.fixbtn.pack_forget()
            if self.firewall.state == "open" and self.firewall_help:
                self.firewall_help.destroy()
                self.firewall_help = None

    def tell_waiting(self):
        """Say it outside this window too when phones cannot connect for a while."""
        if self.online:
            self.waiting = None
        elif self.waiting is None:
            self.waiting = self.last_view
        # Changing networks or waking up takes a few seconds and is not worth a message.
        told = not self.online and self.last_view - self.waiting >= 30
        if told == self.told:
            return
        self.told = told
        self.tray.title = "H.A.L.O." + ("   ·   Waiting for network" if told else "")
        if told:
            self.tray.notify(
                "Phones cannot connect until this PC is back on a network you used before. "
                "To use the current one, open H.A.L.O., choose it and press Connect.",
                "H.A.L.O. is waiting for your network",
            )
        else:
            self.tray.remove_notification()

    def update_view(self):
        before, self.asleep = self.asleep, slept()
        seen, self.last_view = self.last_view, time.monotonic()
        # Modern Standby freezes this app, but Windows may not count it as sleep. A shorter
        # gap only means that the window was busy, for example behind a Windows prompt.
        if self.asleep - before > 1 or self.last_view - seen > 120:
            diary.info("The PC woke after %d s", self.last_view - seen)
            self.woke = True
            if not self.told:
                # The network needs its time again. A message that is out stays valid.
                self.waiting = None
        if self.woke or self.last_view >= self.next_scan:
            self.next_scan = self.last_view + 5
            try:
                self.refresh_networks(addresses(), self.woke)
                self.woke = False
            except (OSError, RuntimeError):
                # Windows can fail to list its adapters while they come back.
                log.warning("Network list unavailable")
        self.tell_waiting()
        self.asus.poll()
        if self.server and self.server.started:
            self.server.config.app.state.live.asus = self.asus.data
        self.keep_awake()
        rows = self.store.devices()
        if self.rows != rows:
            selection = self.devices.curselection()
            selected = self.rows[selection[0]]["id"] if selection else None
            self.rows = rows
            self.devices.delete(0, "end")
            for index, row in enumerate(rows):
                grants = json.loads(row["grants"])
                grants = (
                    "Another PC"
                    if grants == WATCH
                    else ", ".join(grants) or "Monitor only"
                )
                if row["issued"] + SESSION_SECONDS <= time.time():
                    grants = "Expired"
                self.devices.insert(
                    "end", f"{row['id'][-6:].upper()}  ·  {row['name']}  ·  {grants}"
                )
                if row["id"] == selected:
                    self.devices.selection_set(index)
                    self.devices.see(index)
        if self.thread and not self.thread.is_alive() and self.url:
            self.stopped()
        pending = self.store.pending
        seconds = int(pending[1] - time.monotonic()) if pending else 0
        if seconds > 0 and pending[2] == WATCH:
            self.code.configure(text="— — — —")
            self.expiry.configure(text="The code for another PC is in Other PCs")
        elif seconds > 0:
            self.code.configure(text=pending[0][:4] + "  " + pending[0][4:])
            self.expiry.configure(text=f"Single use   ·   {seconds}s remaining")
        else:
            self.code.configure(text="— — — —")
            self.expiry.configure(text="Create a code when ready")
        if self.url and self.server and self.server.started and self.thread.is_alive():
            self.moved = False
            self.status.configure(text=self.url)
            live = self.server.config.app.state.live
            active = [
                live.displays[row["id"]] for row in rows if row["id"] in live.displays
            ]
            screen, seen = max(active, key=lambda i: i[1]) if active else (None, 0)
            if self.stable and self.server.discovery_error is True:
                self.help.configure(
                    text="The .local link could not be announced. H.A.L.O. tries again every ten seconds. For the address link, clear Stable phone link and press Connect.",
                    fg=WARN,
                )
                self.fixbtn.pack_forget()
                self.qr.configure(image="", text="Retry", fg=MUTED, width=14, height=7)
                self.pairbtn.configure(state="disabled")
            else:
                self.pairbtn.configure(state="normal")
                self.qr.configure(image=self.image, text="", width=0, height=0)
                self.check_phone_access()
            heading = TITLE
            if screen and time.monotonic() - seen < 75:
                orientation = (
                    "Landscape" if screen.width > screen.height else "Portrait"
                )
                fit = "Fits" if screen.fits else "Check fit"
                heading = f"H.A.L.O.  ·  {orientation} {screen.width}×{screen.height}  ·  {fit}"
                if screen.weather:
                    heading += "  ·  Weather"
            self.root.title(heading)

    def save_stay(self):
        try:
            self.store.update_settings({"stay_awake": self.stay.get()})
        except (OSError, TypeError, ValueError):
            self.stay.set(not self.stay.get())
            messagebox.showerror(
                "H.A.L.O.",
                "Could not save this choice. Check config.json in Data folder.",
                parent=self.root,
            )
            return
        # No program can overrule the lid, and it is what puts most laptops to sleep.
        if (
            self.stay.get()
            and psutil.sensors_battery()
            and messagebox.askyesno(
                "Keep PC awake",
                "This PC now stays awake while a phone shows the dock. On battery that ends at 30 %.\n\n"
                "Closing the lid or pressing the power button still puts it to sleep. "
                "To change that for the lid, choose Do nothing for it in Windows.\n\n"
                "Open that Windows setting?",
                parent=self.root,
            )
        ):
            open_in_windows("control.exe", arguments=LID)

    def keep_awake(self):
        """Hold off sleep for the phones. Allow for a short gap in the Wi-Fi."""
        if self.server:
            live = self.server.config.app.state.live
            low = live.values.get("plugged") is False and live.values["battery"] < 30
            if not low:
                self.phone_seen = max(self.phone_seen, live.phone_seen)
        wanted = self.stay.get() and time.monotonic() - self.phone_seen < 120
        # Ask again each time, because Windows forgets it when somebody closes the lid.
        hold_awake(wanted)
        if wanted != self.awake:
            self.awake = wanted
            diary.info(
                "The PC %s", "stays awake for a phone" if wanted else "may sleep"
            )

    def stopped(self):
        if self.setup_window and self.setup_window.winfo_exists():
            self.setup_window.destroy()
        # A second copy can fail after the QR has been created. Never leave
        # codes or links on screen pointing at another process.
        self.cancel_code()
        self.url = ""
        self.fixbtn.pack_forget()
        self.port_busy = port_in_use(self.ip)
        if self.port_busy:
            self.status.configure(text=f"Port {PORT} is in use. Waiting to reconnect…")
            owner = port_owner(self.ip)
            halo = owner and os.path.basename(owner).lower().startswith("halo")
            home = os.path.normcase(os.path.expanduser("~"))
            place = os.path.normcase(owner or "")
            if (
                halo
                and place.startswith(os.path.dirname(home) + os.sep)
                and not place.startswith(home + os.sep)
            ):
                text = (
                    "H.A.L.O. runs for another person on this PC. Only one can use it at a "
                    "time. Sign in there and choose Stop & quit, or sign that person out."
                )
            elif halo:
                text = (
                    f"Another copy of H.A.L.O. is running from {os.path.dirname(owner)}. "
                    "Open it from the system tray and use Stop & quit."
                )
            elif owner:
                text = f"{os.path.basename(owner)} is using it. Close that program to continue."
            else:
                text = "Check the tray for another H.A.L.O. and use Stop & quit there."
            self.help.configure(text=text, fg=WARN)
        else:
            self.status.configure(text="Server stopped. Retrying…")
            self.help.configure(
                text="Check the selected address and the agent log in Data folder.",
                fg=MUTED,
            )
        self.qr.configure(image="", text="Offline", fg=MUTED, width=14, height=7)
        for btn in (self.pairbtn, self.openbtn, self.exportbtn):
            btn.configure(state="disabled")
        self.root.title("H.A.L.O.   ·   Offline")

    def edit_permissions(self):
        selection = self.devices.curselection()
        if not selection:
            messagebox.showinfo(
                "Permissions", "Select a paired device first.", parent=self.root
            )
            return
        row = self.rows[selection[0]]
        if row["issued"] + SESSION_SECONDS <= time.time():
            messagebox.showinfo(
                "Permissions",
                "This pairing expired. Create a new pairing code.",
                parent=self.root,
            )
            return
        if json.loads(row["grants"]) == WATCH:
            messagebox.showinfo(
                "Permissions",
                "This is another PC. It can only see the load, temperatures and uptime of this one.",
                parent=self.root,
            )
            return
        return PermissionEditor(self, row)

    def revoke(self):
        if self.devices.curselection():
            self.store.revoke(self.rows[self.devices.curselection()[0]]["id"])

    def find_address(self):
        keys = network_keys() if self.network_key else {}
        match = current_address(
            self.target, self.ip, self.network_key, self.networks, keys
        )
        if not match:
            # Windows can briefly fail to name a network that is still connected. Allow
            # two missed checks. A different network or a lost address stops at once.
            if (
                self.server
                and self.network_key
                and self.networks.get(self.target) == self.ip
                and self.ip not in keys
                and self.unidentified < 2
            ):
                self.unidentified += 1
                return
            match = self.known_network(keys)
        elif self.network_key != self.chosen:
            # Wait for a second look, because an adapter can come and go while waking up.
            back = {ip: key for ip, key in keys.items() if key == self.chosen}
            self.returned = self.returned + 1 if back else 0
            if self.returned > 1:
                match = self.known_network(back) or match
        if not match:
            self.online = False
            return
        self.online = True
        self.unidentified = 0
        if match != (self.target, self.ip):
            if self.network.get() == self.target:
                self.network.set(match[0])
            self.target, self.ip = match

    def known_network(self, keys):
        """Move only to a network the user confirmed, such as Wi-Fi without the cable."""
        for place in self.others:
            label, ip, key = place
            match = current_address(label, ip, key, self.networks, keys)
            if match:
                current = (self.target, self.ip, self.network_key)
                self.others = [current, *(p for p in self.others if p != place)]
                self.network_key, self.returned = key, 0
                return match
        return None

    def refresh_networks(self, available, woke=False):
        """Follow the PC between addresses and networks confirmed by the user."""
        previous = self.ip
        if self.networks != available:
            self.networks = available
            self.network.configure(values=[*available, TAILSCALE])
        self.find_address()
        alive = bool(self.server) and self.thread.is_alive()
        closed = alive and self.server.started and not listening(self.server)
        if closed:
            diary.warning("The port closed by itself. Starting again")
        # After sleep, neither the sockets nor the announced name can be relied on.
        renew = alive and (woke or closed)
        if self.unidentified and (renew or not alive):
            # Keep a running server through a short doubt, but never start one on a guess.
            self.online = False
        # Keep the note until the server runs, because the first start can be refused.
        self.moved = self.moved or previous != self.ip
        if self.server and (renew or not self.online or previous != self.ip):
            self.stop()
            self.start()
        elif self.online and not alive and not (self.server and port_in_use(self.ip)):
            # Windows refuses a new address for a few seconds, so keep trying.
            self.start()

    def start(self):
        self.port_busy = False
        self.phone_reached = 0.0
        self.proof, self.harmless = 0.0, None
        self.fixbtn.pack_forget()
        self.cancel_code()
        if not self.online:
            diary.info("Waiting for a known network")
            self.server = self.thread = self.ca = None
            self.url = ""
            self.status.configure(
                text="Waiting for the saved network"
                if self.network_key
                else f"Waiting for {self.ip}"
            )
            self.help.configure(
                text="Reconnect a network you used before, or choose an address and press Connect.",
                fg=MUTED,
            )
            self.qr.configure(image="", text="Offline", fg=MUTED, width=14, height=7)
            self.openbtn.configure(state="disabled")
            self.exportbtn.configure(state="disabled")
            self.pairbtn.configure(state="disabled")
            self.root.title("H.A.L.O.   ·   Waiting for network")
            return
        try:
            self.server, self.url, self.ca = create_server(
                self.store,
                self.ip,
                stable=self.stable,
                known=[ip for _, ip, _ in self.others],
                **({"serve": self.serve} if self.serve else {}),
            )
        except Exception:
            log.exception("Unable to start on selected address")
            self.server = self.thread = self.ca = None
            self.status.configure(text="Could not start. Retrying…")
            self.help.configure(
                text="The reason is in the agent log in Data folder.", fg=MUTED
            )
            self.qr.configure(image="", text="Offline", fg=MUTED, width=14, height=7)
            for btn in (self.openbtn, self.exportbtn, self.pairbtn):
                btn.configure(state="disabled")
            return
        if self.frames:
            # The game chosen for this session survives a restart of the server.
            frames = self.server.config.app.state.live.frameview
            frames.enabled, frames.target = self.frames
        self.pairbtn.configure(state="disabled")
        self.exportbtn.configure(state="normal" if self.ca else "disabled")
        self.openbtn.configure(
            text="Set up phone" if self.ca else "Open dashboard", state="normal"
        )
        if self.serve:
            text = "Tailscale Serve · Scan the dock QR on your private network."
        elif self.stable:
            text = (
                "Scan this QR, on iPhone with Safari. If the phone warns about the certificate, "
                "close the page and choose Set up phone. If it finds no server, clear Stable "
                "phone link and press Connect."
            )
            if not self.network_key:
                text = (
                    "After a network change, select the adapter again. Keep this link."
                )
        elif self.ca:
            text = (
                "This address has its own certificate. Choose Set up phone once, then scan "
                "this QR. Phones that use the .local link keep it."
            )
            if self.moved:
                text = "The address of this PC changed. " + text
        else:
            text = (
                "To use your phone, choose your Wi-Fi or Ethernet above and press Connect. "
                "Until then, H.A.L.O. only answers on this PC."
            )
        self.advice = text
        self.help.configure(text=text, fg=MUTED)
        if self.ca or self.serve:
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
        diary.info("Serving %s on %s", self.url, self.ip)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

    def connect(self):
        label = self.network.get()
        available = addresses()
        serve = None
        if label == TAILSCALE:
            address = simpledialog.askstring(
                "Private HTTPS with Tailscale",
                "Sign in to the same private Tailscale network on both devices.\n"
                "On the PC, run the following command once in PowerShell\n\n"
                "tailscale serve --bg --https=8765 http://127.0.0.1:8765\n\n"
                "Use private Serve only. Never enable public Funnel.\n"
                "Enter the HTTPS link printed by Serve, including its port.",
                initialvalue=self.serve or "",
                parent=self.root,
            )
            if address is None:
                return
            try:
                serve = serve_origin(address)
            except ValueError as e:
                messagebox.showerror("Tailscale Serve", str(e), parent=self.root)
                return
            label = LOCAL
        if label not in available:
            self.refresh_networks(available)
            messagebox.showinfo("Connection", "Choose an active address from the list.")
            return
        stable = label != LOCAL and self.follow.get()
        key = network_keys().get(available[label]) if label != LOCAL else None
        if stable and self.remember.get() and not key:
            messagebox.showinfo(
                "Connection",
                "Windows could not identify this network. Clear Remember to connect for this session.",
            )
            return
        if label != LOCAL:
            prompt = (
                "Use the .local link on this trusted network? "
                "Install its certificate and pair once. The link stays the same when the address changes."
                if stable
                else "Use this PC's address as the link on this trusted network? It needs its own certificate and pairing, and new ones if the address changes."
            )
            if self.remember.get():
                prompt += " H.A.L.O. then connects by itself at startup, and moves between the networks you confirm here."
            if not messagebox.askokcancel("Phone access", prompt):
                return
        self.stop()
        # Return by itself only to networks that were confirmed with Remember checked.
        folder = self.store.folder
        saved = [preference(folder)[:3], *other_networks(folder)]
        places = saved if self.remember.get() else []
        self.others = [p for p in places if key and p[2] and p[2] != key][:4]
        self.networks = available
        self.network.configure(values=[*available, TAILSCALE])
        self.target, self.ip, self.moved = label, available[label], False
        self.stable, self.network_key, self.serve = stable, key, serve
        self.chosen, self.returned = key, 0
        self.find_address()
        self.start()
        if self.server:
            try:
                remember_connection(
                    self.store.folder,
                    label if self.remember.get() else LOCAL,
                    self.ip,
                    self.network_key,
                    self.serve if self.remember.get() else None,
                    self.others,
                    self.stable,
                )
                if label == LOCAL and not self.serve:
                    self.remember.set(False)
            except OSError:
                messagebox.showwarning(
                    "Connection", "Could not save the startup preference."
                )

    def stop(self):
        if self.setup_window and self.setup_window.winfo_exists():
            self.setup_window.destroy()
        if self.server:
            frames = self.server.config.app.state.live.frameview
            self.frames = frames.enabled, frames.target
            self.server.should_exit = True
            self.thread.join(5)

    def quit(self):
        # Let a new copy start while this one finishes closing.
        if self.instance:
            self.instance.close()
        self.asus.close()
        self.tray.stop()
        self.stop()
        self.ended.set()
        self.root.destroy()

    def end_session(self):
        """Windows may end this program as soon as this returns, so finish first."""
        self.root.after(0, self.quit)
        self.ended.wait(4)


def main(resume_ip=None, adapter=None, tray=False):
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        handlers=[
            RotatingFileHandler(
                DATA / "agent.log", maxBytes=1_048_576, backupCount=2, encoding="utf-8"
            )
        ],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        level=logging.WARNING,
    )
    diary.setLevel(logging.INFO)
    # A windowed app has no console, so an error in a background thread would vanish.
    threading.excepthook = lambda failure: log.error(
        "Background thread failed",
        exc_info=(failure.exc_type, failure.exc_value, failure.exc_traceback),
    )
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    instance = Instance(DATA)
    root = tk.Tk()
    if not instance.first:
        # Two copies would share pairings and compete for the port.
        root.withdraw()
        if not tray and not instance.show_first():
            messagebox.showinfo(
                "H.A.L.O.",
                "H.A.L.O. is already running as administrator. Open it from the system tray.",
            )
        root.destroy()
        return
    if tray:
        root.withdraw()
    fit_text(root)
    for kind in ("Tk", "Toplevel"):
        root.bind_class(kind, "<Configure>", stay_on_screen, add="+")
    try:
        panel = Panel(root, resume_ip, adapter, instance)
        if tray and panel.target == LOCAL and not panel.serve:
            # No phone can connect yet, so there is something to do in the window.
            root.deiconify()
        root.mainloop()
    except Exception as exc:
        log.exception("Desktop startup failed")
        messagebox.showerror("H.A.L.O.", str(exc))


if __name__ == "__main__":
    main()
