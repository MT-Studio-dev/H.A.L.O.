"""The window that connects PCs. One of them makes a code, the other one uses it."""

import logging
import socket
import ssl
import threading
import time
import tkinter as tk
from tkinter import ttk

from .pcs import add_pc, leave_pc, pc_code, pc_link
from .store import WATCH

diary = logging.getLogger("agent.connection")
STATES = {"Renew": "Add it again", "Stranger": "Other certificate"}


def explain(problem, link):
    """What the user can do. The details are in the log."""
    diary.info("The other PC could not be added (%r)", problem)
    if isinstance(problem, ValueError):
        return str(problem)
    if "certificate has expired" in str(problem):
        return "Restart H.A.L.O. on the other PC, then create a new code there."
    if "is not valid for" in str(problem):
        return "The other PC shows a different link. Enter exactly the one next to the code."
    if isinstance(problem, socket.gaierror):
        return (
            "This network does not pass on the name of the other PC. There, clear Stable "
            "phone link, press Connect, and use the link and a new code from then on."
        )
    return (
        f"Nothing answers at {link}. Check that H.A.L.O. runs there and shows this link, "
        "and that both PCs are on the same network."
    )


class PcEditor(tk.Toplevel):
    def __init__(self, panel, colors):
        super().__init__(panel.root)
        self.panel = panel
        self.timer = None
        bg, field, fg, muted, mint = colors
        self.title("H.A.L.O.  ·  Other PCs")
        self.configure(bg=bg, padx=22, pady=16)
        self.transient(panel.root)
        self.resizable(False, False)
        self.bind("<Escape>", lambda _event: self.destroy())

        def label(text, color=fg, size=10, font="Segoe UI"):
            item = tk.Label(
                self,
                text=text,
                bg=bg,
                fg=color,
                font=(font, size),
                wraplength="323p",  # Points grow with the text. 430 pixels at 100 %.
                justify="left",
                anchor="w",
            )
            item.pack(fill="x", pady=(4, 3))
            return item

        def bar():
            row = tk.Frame(self, bg=bg)
            row.pack(fill="x", pady=(0, 6))
            return row

        def button(where, text, fn, primary=False, side="right"):
            item = tk.Button(
                where,
                text=text,
                command=fn,
                bg=mint if primary else field,
                fg=bg if primary else fg,
                relief="flat",
                padx=12,
                pady=5,
                font=("Segoe UI Semibold", 10),
            )
            item.pack(side=side, padx=(8, 0) if side == "right" else 0)
            return item

        def entry(where, font="Segoe UI"):
            item = tk.Entry(
                where,
                bg=field,
                fg=fg,
                insertbackground=mint,
                relief="flat",
                font=(font, 11),
            )
            item.pack(side="left", fill="x", expand=True, ipady=5)
            item.bind("<Return>", lambda _event: self.add.invoke())
            return item

        label("Show another PC here", mint, 14)
        label(
            "Phones with Connected services access then list it in the PCs profile. It can only be watched.",
            muted,
        )
        self.list = ttk.Treeview(
            self,
            columns=("name", "state"),
            show="headings",
            height=3,
            selectmode="browse",
        )
        for key, title, width in (("name", "PC", 270), ("state", "State", 150)):
            self.list.heading(key, text=title, anchor="w")
            self.list.column(key, width=width, anchor="w")
        self.list.pack(fill="x", pady=(4, 6))
        # Not <<TreeviewSelect>>, which also fires when a changed state redraws the list.
        for event in ("<ButtonRelease-1>", "<KeyRelease-Up>", "<KeyRelease-Down>"):
            self.list.bind(event, self.fill)
        button(bar(), "Remove selected", self.remove)
        label("Link that H.A.L.O. shows on the other PC")
        self.link = entry(bar())
        label("Code from Other PCs → New code on the other PC")
        row = bar()
        self.add = button(row, "Add PC", self.connect, True)
        self.code = entry(row, "Consolas")
        self.message = label("", mint)
        label("Show this PC on another one", mint, 14)
        label(
            "Create a code and enter it there together with this link. Check Remember this connection at startup, so that this PC returns by itself.",
            muted,
        )
        self.invitation = label("", fg, 11, "Consolas")
        self.expiry = label("", muted, 9)
        row = bar()
        button(row, "New code", self.invite, True, "left")
        button(row, "Close", self.destroy)
        self.refresh()

    def saved(self):
        pcs = self.panel.store.cfg.get("pcs")
        return dict(pcs) if isinstance(pcs, dict) else {}

    def save(self, pcs):
        try:
            self.panel.store.update_settings({"pcs": pcs})
        except (OSError, TypeError, ValueError) as exc:
            diary.info("The list of other PCs could not be saved (%r)", exc)
            self.say("Could not save. Check config.json in Data folder.")
            return False
        return True

    def say(self, text):
        if self.winfo_exists():
            self.message.configure(text=text)

    def fill(self, _event=None):
        """The link of a PC that has to be added again."""
        for row in self.list.selection():
            pc = self.saved().get(self.list.set(row, "name"))
            self.link.delete(0, "end")
            self.link.insert(0, pc.get("link", "") if isinstance(pc, dict) else "")

    def ask(self, then, fn, *args):
        """Another PC can be slow. Never block the window that keeps the phones connected."""
        result = []

        def work():
            try:
                result.append((fn(*args), None))
            except Exception as exc:  # noqa: BLE001 - explained to the user
                result.append((None, exc))

        def wait():
            if result:
                then(*result[0])
            else:
                # Not a timer of this window. The answer counts even after it was closed.
                self.panel.root.after(100, wait)

        threading.Thread(target=work, daemon=True).start()
        wait()

    def connect(self):
        try:
            link = pc_link(self.link.get())
        except ValueError as exc:
            self.say(str(exc))
            return
        if link == self.panel.url:
            self.say("This is the link of this PC. Enter the one of the other PC.")
            return
        name = str(self.panel.store.cfg.get("name") or "").strip()
        here = name or socket.gethostname()
        self.add.configure(state="disabled")
        self.say("Asking the other PC…")

        def added(answer, problem):
            if self.winfo_exists():
                self.add.configure(state="normal")
            if problem:
                self.say(explain(problem, link))
                return
            host, entry = answer
            pcs = self.saved()
            # Adding a PC again renews it, for example after 90 days. Its address may belong
            # to another PC by now, so the name can change as well.
            old = next(
                (
                    name
                    for name, pc in pcs.items()
                    if isinstance(pc, dict) and pc.get("link") == link
                ),
                None,
            )
            name = base = "".join(filter(str.isprintable, host)).strip()[:40] or "PC"
            number = 2
            while name in pcs and name != old:
                name, number = f"{base} {number}", number + 1
            renewed = {name if key == old else key: pc for key, pc in pcs.items()}
            renewed[name] = entry
            if not self.save(renewed):
                # Nobody could use this session any more.
                self.ask(lambda *_: None, leave_pc, entry)
                return
            if self.winfo_exists():
                self.link.delete(0, "end")
                self.code.delete(0, "end")
            self.say(f"{name} is added.")
            if old:
                self.ask(lambda *_: None, leave_pc, pcs[old])

        self.ask(added, add_pc, link, self.code.get(), here[:40])

    def remove(self):
        rows = self.list.selection()
        if not rows:
            self.say("Select a PC in the list first.")
            return
        name = self.list.set(rows[0], "name")
        pcs = self.saved()
        pc = pcs.pop(name, None)
        if not self.save(pcs):
            return
        self.say(f"{name} is removed.")

        def left(done, _problem):
            if not done:
                self.say(
                    f"{name} is removed here, but did not answer. To end its session as well, revoke this PC in the device list there."
                )

        self.ask(left, leave_pc, pc)

    def invite(self):
        panel = self.panel
        if not (panel.ca and panel.server and panel.server.started):
            self.expiry.configure(
                text="First choose the Ethernet or Wi-Fi address in the main window and press Connect."
            )
            return
        panel.store.issue(WATCH)
        self.refresh()

    def show_invitation(self):
        """The code that is valid now, also after this window was closed and opened again."""
        panel, pending = self.panel, self.panel.store.pending
        left = int(pending[1] - time.monotonic()) if pending else 0
        if left > 0 and pending[2] == WATCH and panel.ca:
            leaf = (panel.ca.parent / "server.pem").read_text(encoding="ascii")
            code = pc_code(pending[0], ssl.PEM_cert_to_DER_cert(leaf))
            self.invitation.configure(text=f"{panel.url}\n{code}")
            self.expiry.configure(text=f"Single use   ·   {left}s remaining")
        elif self.invitation.cget("text"):
            self.invitation.configure(text="")
            self.expiry.configure(text="The code was used or is no longer valid.")

    def refresh(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = self.after(1000, self.refresh)
        self.show_invitation()
        server = self.panel.server
        live = server.config.app.state.live if server and server.started else None
        states = live.links.data.get("pcs", {}) if live else {}
        rows = []
        for name in self.saved():
            state = states.get(name, {}).get("state", "Waiting")
            rows.append((name, STATES.get(state, state)))
        shown = [self.list.item(row, "values") for row in self.list.get_children()]
        if [tuple(row) for row in shown] != rows:
            selected = [self.list.set(row, "name") for row in self.list.selection()]
            self.list.delete(*self.list.get_children())
            for values in rows:
                row = self.list.insert("", "end", values=values)
                if values[0] in selected:
                    self.list.selection_set(row)

    def destroy(self):
        self.after_cancel(self.timer)
        super().destroy()
