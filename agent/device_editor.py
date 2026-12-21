"""Local setup forms for optional adapters. Existing credentials are never displayed."""

import json
import tkinter as tk
from tkinter import ttk

from .devices import home_settings, mqtt_settings


def mapping(raw):
    def unique(items):
        result = {}
        for name, value in items:
            if name in result:
                raise ValueError("Each name must be unique.")
            result[name] = value
        return result

    try:
        result = json.loads(raw or "{}", object_pairs_hook=unique)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Check the device list on line {exc.lineno}.") from None
    if not isinstance(result, dict):
        raise TypeError("Use a JSON object for each device list.")
    return result


class DeviceForm:
    def __init__(self, tabs, cfg, kind, colors):
        bg, panel, fg, muted, mint = colors
        self.kind = kind
        self.original = cfg.get(kind)
        self.config = self.original if isinstance(self.original, dict) else {}
        mqtt = kind == "mqtt"
        self.title = "MQTT" if mqtt else "Home Assistant"
        page = tk.Frame(tabs, bg=bg, padx=12, pady=10)
        tabs.add(page, text=f"  {self.title}  ")
        self.enabled = tk.BooleanVar(page, value=bool(self.original))

        def switch(parent, label, value):
            tk.Checkbutton(
                parent,
                text=label,
                variable=value,
                bg=bg,
                fg=fg,
                activebackground=bg,
                activeforeground=mint,
                selectcolor=panel,
                font=("Segoe UI", 10),
            ).pack(side="left")

        def label(text, color=muted):
            obj = tk.Label(
                page,
                text=text,
                bg=bg,
                fg=color,
                font=("Segoe UI", 10),
                justify="left",
                anchor="w",
                wraplength=455,
            )
            obj.pack(fill="x", pady=(3, 2))
            return obj

        def field(name, key, secret=False):
            label(
                name
                + (
                    "  ·  Leave blank to keep"
                    if secret and self.config.get(key)
                    else ""
                )
            )
            widget = tk.Entry(
                page,
                show="*" if secret else "",
                width=44,
                bg=panel,
                fg=fg,
                insertbackground=mint,
                relief="flat",
                font=("Segoe UI", 10),
            )
            widget.pack(fill="x", ipady=4)
            if not secret:
                widget.insert(0, self.config.get(key, ""))
            return widget

        def editor(title, key, example, rows):
            label(title)
            widget = tk.Text(
                page,
                width=45,
                height=rows,
                bg=panel,
                fg=fg,
                insertbackground=mint,
                relief="flat",
                font=("Consolas", 10),
                wrap="word",
                undo=True,
            )
            widget.pack(fill="x", ipady=2)
            widget.insert(
                "1.0",
                json.dumps(self.config.get(key, {}), ensure_ascii=False, indent=2),
            )

            def fill():
                if widget.get("1.0", "end").strip() in ("", "{}"):
                    widget.delete("1.0", "end")
                    widget.insert(
                        "1.0", json.dumps(example, ensure_ascii=False, indent=2)
                    )

            ttk.Button(page, text="Insert example in empty list", command=fill).pack(
                anchor="w", pady=(3, 0)
            )
            return widget

        bar = tk.Frame(page, bg=bg)
        bar.pack(fill="x")
        switch(bar, "Enable " + self.title, self.enabled)
        if mqtt:
            self.tls = tk.BooleanVar(
                page, value=self.config.get("tls", not self.original) is True
            )
            switch(bar, "Use TLS", self.tls)
        self.status = label("", mint)
        self.address = field(
            "Broker host" if mqtt else "Server URL  ·  e.g. https://home.example.net",
            "host" if mqtt else "url",
        )
        if mqtt:
            self.port = field("Port  ·  Default 8883 with TLS or 1883 without", "port")
            self.username = field("Username  ·  Optional", "user")
            self.secret = field("Password", "password", True)
            self.items = editor(
                "Sensor names and topics  ·  JSON",
                "sensors",
                {"Room": {"topic": "desk/env", "field": "temp", "unit": "°C"}},
                4,
            )
            self.actions = editor(
                "Approved actions  ·  JSON",
                "actions",
                {"Desk light on": {"topic": "desk/light/set", "payload": "ON"}},
                3,
            )
        else:
            self.secret = field("Long-lived access token", "token", True)
            self.items = editor(
                "Names and entity IDs  ·  JSON",
                "entities",
                {"Desk light": "light.desk", "Room": "sensor.room_temperature"},
                7,
            )
            label(
                "Only lights, switches, fans and input booleans can be toggled. Other entities are read only."
            )
        label(
            "Save and restart H.A.L.O. to apply device changes. Disabling and saving removes this setup. Credentials are stored in the PC configuration file."
        )

    def changes(self):
        if not self.enabled.get():
            return {self.kind: None} if self.original else {}
        old = self.config
        cfg = old.copy()
        address = self.address.get().strip()
        secret = self.secret.get()
        entries = mapping(self.items.get("1.0", "end").strip())
        if self.kind == "mqtt":
            port = self.port.get().strip()
            if port and not port.isdecimal():
                raise ValueError("Enter a numeric MQTT port.")
            tls = self.tls.get()
            port = int(port) if port else (8883 if tls else 1883)
            user = self.username.get().strip()
            if (
                old.get("password")
                and not secret
                and (
                    address != old.get("host")
                    or user != old.get("user", "")
                    or tls != old.get("tls", False)
                    or port != old.get("port", 8883 if tls else 1883)
                )
            ):
                raise ValueError(
                    "Re-enter the password for the changed broker or account."
                )
            if secret and not user:
                raise ValueError("Enter a username with the MQTT password.")
            cfg.update(
                host=address,
                user=user,
                password=secret or old.get("password", ""),
                port=port,
                tls=tls,
                sensors=entries,
                actions=mapping(self.actions.get("1.0", "end").strip()),
            )
            mqtt_settings(cfg)
        else:
            if address != old.get("url") and not secret:
                raise ValueError("Enter the token for this Home Assistant server.")
            cfg.update(
                url=address, token=secret or old.get("token", ""), entities=entries
            )
            home_settings(cfg)
        return {self.kind: cfg} if cfg != old else {}
