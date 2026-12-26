"""Exercise desk network changes without touching any real adapter or Windows action."""

import ctypes
import gc
import json
import os
import socket
import sqlite3
import threading
import time
import weakref
from pathlib import Path
from tkinter import font, ttk
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest
from cryptography import x509

from agent import VERSION, desktop, discovery, host
from agent.discovery import current_address, phone_name
from agent.host import (
    LOCAL,
    certificates,
    choose_connection,
    other_networks,
    port_in_use,
    port_owner,
    preference,
    remember_connection,
    saved_connection,
)
from agent.store import WATCH, Store

LOCAL_ONLY = (LOCAL, "127.0.0.1")
IP = "192.168.20.5"
ETH = ("Ethernet    " + IP, IP)
WIFI = ("Wi-Fi    " + IP, IP)
KEY = "a" * 32 + ":" + "b" * 32
NEW = ("Ethernet    192.168.20.18", "192.168.20.18")


def double(**values):
    """A running server that no phone has contacted yet."""
    return Mock(
        **{
            "started": True,
            "trouble": lambda: None,
            "shown": "test",
            "visits": dict,
            "config.app.state.live.phone_seen": float("-inf"),
            # One open listening socket, as asyncio reports it.
            "servers": [SimpleNamespace(sockets=[Mock(fileno=lambda: 7)])],
            **values,
        }
    )


def running(**values):
    """A server double whose thread lives until the panel stops it."""
    server = double(discovery_error=False, **values)

    def run():
        while server.should_exit is not True:
            time.sleep(0.005)

    server.run = run
    return server


@pytest.fixture(autouse=True)
def firewall(monkeypatch):
    """Never read this PC's real firewall from a panel test."""
    check = Mock(state="open")
    monkeypatch.setattr(desktop, "FirewallCheck", lambda: check)
    return check


def test_address_change_keeps_the_selected_adapter_and_network():
    online = dict([LOCAL_ONLY, NEW])
    assert current_address(*ETH, KEY, online, {NEW[1]: KEY}) == NEW
    assert current_address(*ETH, KEY, online, {NEW[1]: "different"}) is None
    assert current_address(*ETH, KEY, dict([WIFI]), {IP: KEY}) is None
    assert current_address(*ETH, KEY, dict([ETH]), {IP: "hotspot"}) is None
    assert current_address(*ETH, KEY, online, {}) is None
    assert current_address(*ETH, None, online, {}) is None
    online.update({"Ethernet    192.168.20.20": "192.168.20.20"})
    assert (
        current_address(*ETH, KEY, online, {ip: KEY for ip in online.values()}) is None
    )


def test_hostname_is_local_persistent_and_validated(tmp_path):
    name = phone_name(tmp_path)
    assert name == phone_name(tmp_path) and name.endswith(".local")
    ca = certificates(tmp_path, name)[0]
    saved = ca.read_bytes()
    remember_connection(tmp_path, *ETH, KEY)
    assert preference(tmp_path) == (*ETH, KEY, True)
    assert certificates(tmp_path, phone_name(tmp_path))[0].read_bytes() == saved
    (tmp_path / "phone-name.txt").write_text("outside.example")
    assert saved_connection(tmp_path) == LOCAL_ONLY
    with pytest.raises(ValueError):
        phone_name(tmp_path)
    with pytest.raises(ValueError):
        certificates(tmp_path, "../other")


def test_version_matches_release():
    assert (
        VERSION
        == json.loads(Path("package.json").read_text(encoding="utf-8"))["version"]
    )


def test_remember_is_opt_in_and_validated(tmp_path):
    lan = dict([LOCAL_ONLY, ETH])
    assert choose_connection(tmp_path, lan) == LOCAL_ONLY
    assert choose_connection(tmp_path, lan, IP) == ETH
    assert choose_connection(tmp_path, lan, "0.0.0.0") == LOCAL_ONLY
    remember_connection(tmp_path, *ETH)
    assert saved_connection(tmp_path) == LOCAL_ONLY
    certificates(tmp_path, IP)
    assert saved_connection(tmp_path) == ETH
    assert choose_connection(tmp_path, dict([LOCAL_ONLY, WIFI])) == ETH
    remember_connection(tmp_path, *LOCAL_ONLY)
    assert choose_connection(tmp_path, lan) == LOCAL_ONLY
    assert choose_connection(tmp_path, dict([LOCAL_ONLY, WIFI]), IP, "Ethernet") == ETH
    for invalid in ("broken", "null", '{"ip":"0.0.0.0","label":"Wi-Fi    0.0.0.0"}'):
        (tmp_path / "connection.json").write_text(invalid, encoding="utf-8")
        assert saved_connection(tmp_path) == LOCAL_ONLY


def test_workspace_editor_add_remove_cancel_and_save(tmp_path, tk_app):
    panel = SimpleNamespace(root=tk_app, store=Store(tmp_path), server=None)
    editor = desktop.ServiceEditor(panel)
    editor.withdraw()
    editor.name.insert(0, "Local")
    editor.url.insert(0, "http://127.0.0.1:9000/health")
    assert editor.apply()
    editor.repo.insert(0, "team/dock")
    path = tmp_path / "test.ics"
    path.write_text("BEGIN:VCALENDAR\nEND:VCALENDAR\n")
    editor.set_calendar(str(path))
    assert not editor.titles.get()
    editor.titles.set(True)
    editor.save()
    assert panel.store.cfg["calendar_file"] == str(path)
    assert panel.store.cfg["calendar_titles"]
    assert panel.store.cfg["services"] == {"Local": "http://127.0.0.1:9000/health"}
    assert panel.store.cfg["github"] == "team/dock"
    editor = desktop.ServiceEditor(panel)
    editor.withdraw()
    editor.checks.selection_set("0")
    editor.load(None)
    editor.remove()
    editor.destroy()
    assert "Local" in panel.store.cfg["services"]
    editor = desktop.ServiceEditor(panel)
    editor.withdraw()
    editor.checks.selection_set("0")
    editor.load(None)
    editor.remove()
    editor.save()
    assert not panel.store.cfg["services"]


def test_phone_setup_dialog_switches_links_and_stops_on_close(tmp_path, tk_app):
    ip = "127.0.0.1"
    certificates(tmp_path, ip)
    panel = SimpleNamespace(
        root=tk_app,
        ip=ip,
        store=Store(tmp_path),
        ca=certificates(tmp_path, phone_name(tmp_path))[0],
        phone_reached=0.0,
        firewall_problem=lambda: "",
    )
    dialog = desktop.PhoneSetup(panel)
    dialog.withdraw()
    try:
        old = dialog.download
        assert old.url.startswith("https://")
        assert panel.ca.parent.name in dialog.fingerprint.cget("text")
        dialog.start(None)
        assert not old.worker.is_alive()
        fresh = dialog.download
        assert fresh.url.startswith("http://")
        assert fresh.fingerprint == old.fingerprint
        assert fresh.path != old.path
    finally:
        dialog.destroy()
    assert not fresh.worker.is_alive()


def test_panel_recovers_after_dhcp_and_restart(tmp_path, monkeypatch, tk_app):
    store = Store(tmp_path)
    hostname = phone_name(tmp_path)
    root_cert = certificates(tmp_path, hostname)[0]
    remember_connection(tmp_path, *ETH, KEY)
    online = dict([LOCAL_ONLY, NEW])
    keys = {NEW[1]: KEY}
    monkeypatch.setattr(desktop, "addresses", lambda: online)
    monkeypatch.setattr(desktop, "network_keys", lambda: keys)
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    workers = []

    def start(_store, ip, stable=False, **_):
        assert stable
        server = double(discovery_error=False)
        stop = threading.Event()
        server.run = lambda: stop.wait(8)
        workers.append((ip, stop))
        return server, f"https://{hostname}:8765", root_cert

    monkeypatch.setattr(desktop, "create_server", start)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root)
        assert panel.ip == NEW[1] and panel.target == NEW[0]
        assert panel.network.get() == NEW[0] and panel.remember.get()
        url = panel.url
        panel.issue()
        assert store.pending
        workers[-1][1].set()
        keys[IP] = KEY
        panel.refresh_networks(dict([LOCAL_ONLY, ETH]))
        assert panel.ip == IP and panel.url == url and panel.ca == root_cert
        assert not store.pending
        workers[-1][1].set()
        keys[IP] = "other network"
        panel.refresh_networks(dict([LOCAL_ONLY, ETH]))
        assert not panel.server and not panel.url
        keys[IP] = KEY
        panel.refresh_networks(dict([LOCAL_ONLY, ETH]))
        assert panel.url == url
        assert [ip for ip, _ in workers] == [NEW[1], IP, IP]
    finally:
        for _, stop in workers:
            stop.set()
        root.destroy()
    del panel, root
    gc.collect()


def test_editor_saves_only_selected_row_and_cancel_does_nothing(
    tmp_path, monkeypatch, tk_app
):
    store = Store(tmp_path)
    # Simulate a previously paired but disconnected Ethernet adapter. The editor
    # must work offline and must never start a second real server on port 8765.
    certificates(tmp_path, IP)
    one = store.add("iPhone", ["control"])
    two = store.add("iPhone", ["power"])
    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY]))
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root, IP, "Ethernet")
        assert panel.server is None
        index = next(
            i
            for i, row in enumerate(panel.rows)
            if row["id"] == store.device(one)["id"]
        )
        panel.devices.selection_set(index)
        dialog = panel.edit_permissions()
        assert dialog.grants["control"].get()
        dialog.grants["power"].set(True)
        toggles = [weakref.ref(v) for v in dialog.grants.values()]
        dialog.destroy()
        assert all(ref() is None for ref in toggles)
        assert store.device(one)["grants"] == ["control"]
        dialog = panel.edit_permissions()
        dialog.grants["control"].set(False)
        dialog.grants["integrations"].set(True)
        dialog.save_button.invoke()
        panel.tick()
        assert store.device(one)["grants"] == ["integrations"]
        assert store.device(two)["grants"] == ["power"]
        assert panel.devices.curselection() == (index,)
        dialog = panel.edit_permissions()
        dialog.grants["integrations"].set(False)
        dialog.save_button.invoke()
        assert store.device(one)["grants"] == []
        assert panel.grants["control"].get() and not panel.grants["integrations"].get()
    finally:
        root.destroy()
    del dialog, panel, root
    gc.collect()


def test_panel_waits_for_original_adapter(tmp_path, monkeypatch, tk_app):
    store = Store(tmp_path)
    ca = certificates(tmp_path, IP)[0]
    before = ca.read_bytes()
    offline = dict([LOCAL_ONLY, WIFI])
    online = dict([LOCAL_ONLY, ETH])
    monkeypatch.setattr(desktop, "addresses", lambda: offline)
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    server = double()
    stop = threading.Event()
    server.run = lambda: stop.wait(2)
    start = Mock(return_value=(server, f"https://{IP}:8765", ca))
    monkeypatch.setattr(desktop, "create_server", start)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root, IP, "Ethernet")
        assert not start.called
        panel.show_sensors()
        panel.sensor_panel.withdraw()
        assert panel.sensor_panel.winfo_exists()
        panel.sensor_panel.destroy()
        assert "Waiting" in panel.status.cget("text")
        assert panel.pairbtn.cget("state") == "disabled"
        assert not panel.qr.cget("image")
        panel.refresh_networks(online)
        start.assert_called_once_with(store, IP, stable=True, known=[])
        assert panel.qr.cget("image")
        panel.issue()
        assert store.pending
        stop.set()
        panel.refresh_networks(offline)
        assert server.should_exit
        assert store.pending is None
        assert not panel.qr.cget("image")
        panel.refresh_networks(offline)
        assert start.call_count == 1
        panel.refresh_networks(online)
        assert start.call_count == 2
        assert before == ca.read_bytes()
    finally:
        stop.set()
        root.destroy()
    # Finalize Tcl variables on this thread before the transport test starts a worker.
    del panel, root
    gc.collect()


def test_port_conflict_recovers_pairing_on_same_adapter(tmp_path, monkeypatch, tk_app):
    """A failed second window should recover when the first listener exits."""
    store = Store(tmp_path)
    ca = certificates(tmp_path, IP)[0]
    online = dict([LOCAL_ONLY, ETH])
    monkeypatch.setattr(desktop, "addresses", lambda: online)
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    monkeypatch.setattr(
        desktop, "port_in_use", lambda ip: port_in_use("127.0.0.1", port)
    )
    blocked = double(started=False)
    ready = double()
    quit_server = threading.Event()
    ready.run = lambda: quit_server.wait(5)
    url = f"https://{IP}:8765"
    create = Mock(side_effect=[(blocked, url, ca), (ready, url, ca)])
    monkeypatch.setattr(desktop, "create_server", create)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root, IP, "Ethernet")
        panel.thread.join(1)
        panel.tick()
        assert "in use" in panel.status.cget("text")
        assert panel.pairbtn.cget("state") == "disabled"
        assert not panel.qr.cget("image")
        panel.issue()
        assert store.pending is None
        panel.refresh_networks(online)
        assert create.call_count == 1
        listener.close()
        panel.refresh_networks(online)
        panel.tick()
        assert create.call_count == 2
        assert panel.status.cget("text") == url
        assert panel.qr.cget("image")
        assert panel.pairbtn.cget("state") == "normal"
        panel.pairbtn.invoke()
        assert store.pending and len(store.pending[0]) == 8
        assert store.redeem(store.pending[0], "Test display")
    finally:
        quit_server.set()
        listener.close()
        root.destroy()
    del panel, root
    gc.collect()


def test_device_forms_save_cancel_and_preserve_secrets(tmp_path, tk_app):
    panel = SimpleNamespace(root=tk_app, store=Store(tmp_path), server=None)

    def editor():
        window = desktop.ServiceEditor(panel)
        window.withdraw()
        window.update_idletasks()
        return window

    def fill(widget, text):
        widget.delete("1.0", "end")
        widget.insert("1.0", text)

    first = editor()
    variables = [
        weakref.ref(v)
        for v in (
            first.titles,
            first.broker.enabled,
            first.broker.tls,
            first.home.enabled,
        )
    ]
    assert len(first.tabs.tabs()) == 4
    broker = first.broker
    broker.enabled.set(True)
    broker.address.insert(0, "localhost")
    broker.username.insert(0, "local")
    broker.secret.insert(0, "fixture-password")
    fill(broker.items, '{"Room":"temp","Room":"duplicate"}')
    first.save()
    assert first.winfo_exists() and "unique" in first.message.cget("text")
    assert panel.store.cfg["mqtt"] is None
    fill(broker.items, '{"Room":"desk/temp"}')
    fill(broker.actions, '{"Light":{"topic":"desk/set","payload":"ON"}}')
    home = first.home
    home.enabled.set(True)
    home.address.insert(0, "https://home.test")
    home.secret.insert(0, "fixture-token")
    fill(home.items, '{"Light":"light.desk"}')
    first.save()
    assert not first.winfo_exists()
    assert all(ref() is None for ref in variables)
    assert first.refresh_timer not in tk_app.tk.call("after", "info")
    settings = Store(tmp_path).cfg
    assert settings["mqtt"]["port"] == 8883 and settings["mqtt"]["tls"]
    assert settings["home_assistant"]["token"] == "fixture-token"
    second = editor()
    assert not second.broker.secret.get() and not second.home.secret.get()
    assert not second.broker.changes() and not second.home.changes()
    second.broker.address.insert(0, "changed.")
    second.save()
    assert "Re-enter" in second.message.cget("text")
    second.destroy()
    assert Store(tmp_path).cfg == settings
    third = editor()
    third.home.address.insert("end", "/new")
    third.save()
    assert "token" in third.message.cget("text")
    third.broker.enabled.set(False)
    third.home.enabled.set(False)
    third.save()
    assert Store(tmp_path).cfg["mqtt"] is None
    assert Store(tmp_path).cfg["home_assistant"] is None
    del first, second, third, broker, home
    gc.collect()


def test_panel_tolerates_a_brief_network_lookup_failure(tmp_path, monkeypatch, tk_app):
    store = Store(tmp_path)
    certificates(tmp_path, phone_name(tmp_path))
    remember_connection(tmp_path, *ETH, KEY)
    online = dict([LOCAL_ONLY, ETH])
    keys = {IP: KEY}
    monkeypatch.setattr(desktop, "addresses", lambda: online)
    monkeypatch.setattr(desktop, "network_keys", lambda: keys)
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    starts = []

    def start(_store, ip, stable=False, **_):
        starts.append(ip)
        return running(), "https://test:8765", None

    monkeypatch.setattr(desktop, "create_server", start)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root)
        server = panel.server
        # Windows sometimes cannot identify the network while the adapter is still up.
        for _ in range(2):
            for _ in range(2):
                keys.clear()
                panel.refresh_networks(online)
                assert panel.server is server and server.should_exit is not True
            keys[IP] = KEY
            panel.refresh_networks(online)
        assert starts == [IP]
        # It must not keep serving on a network that stays unidentified.
        keys.clear()
        for _ in range(3):
            panel.refresh_networks(online)
        assert server.should_exit is True and panel.server is None
        keys[IP] = KEY
        panel.refresh_networks(online)
        assert starts == [IP, IP]
        # A different network, or a lost adapter, still stops at once.
        keys[IP] = "other network"
        panel.refresh_networks(online)
        assert panel.server is None
        keys[IP] = KEY
        panel.refresh_networks(online)
        keys.clear()
        panel.refresh_networks(dict([LOCAL_ONLY]))
        assert panel.server is None
    finally:
        panel.stop()
        root.destroy()
    del panel, root
    gc.collect()


def test_panel_keeps_refreshing_after_an_error(tmp_path, monkeypatch, tk_app):
    store = Store(tmp_path)
    certificates(tmp_path, IP)
    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY]))
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    log = Mock()
    monkeypatch.setattr(desktop, "log", log)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    try:
        panel = desktop.Panel(root, IP, "Ethernet")
        with monkeypatch.context() as patch:
            patch.setattr(
                store, "devices", Mock(side_effect=sqlite3.OperationalError("locked"))
            )
            for _ in range(3):
                panel.tick()
                assert panel.tick_timer in root.tk.splitlist(
                    root.tk.call("after", "info")
                )
        log.exception.assert_called_once()
        store.add("iPhone", [])
        panel.tick()
        assert "iPhone" in panel.devices.get(0)
    finally:
        root.destroy()
    del panel, root
    gc.collect()


@pytest.fixture
def phone_panel(tmp_path, monkeypatch, tk_app):
    """A panel serving the stable link, without a real server, tray or adapter."""
    store = Store(tmp_path)
    ca = certificates(tmp_path, phone_name(tmp_path))[0]
    remember_connection(tmp_path, *ETH, KEY)
    server = running()
    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY, ETH]))
    monkeypatch.setattr(desktop, "network_keys", lambda: {IP: KEY})
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    monkeypatch.setattr(
        desktop, "create_server", lambda *_a, **_k: (server, "https://test:8765", ca)
    )
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    panel = desktop.Panel(root, instance=Mock(requested=lambda: False))
    yield panel
    panel.stop()
    root.destroy()
    del panel, root
    gc.collect()


def test_panel_names_the_step_that_failed(phone_panel, firewall):
    panel, server = phone_panel, phone_panel.server

    def shown():
        panel.tick()
        assert not panel.tick_error
        return panel.help.cget("text"), bool(panel.fixbtn.winfo_manager())

    normal = shown()
    assert "choose Set up phone" in normal[0] and "Safari" in normal[0]
    assert not normal[1]
    assert firewall.poll.call_args.args == (IP, [(6, 8765), (6, 8766), (17, 5353)])
    # Network access
    firewall.state = "missing"
    text, fix = shown()
    assert "does not yet let this copy" in text and fix
    firewall.state = "open"
    assert shown() == normal
    # Address lookup. The phone downloaded the certificate from the numeric address.
    panel.phone_reached = 50.0
    text, fix = shown()
    assert all(x in text for x in ("Safari", "Local Network", "Nearby devices"))
    assert "clear Stable phone link" in text and not fix
    # Another phone that uses the address says nothing about lookups.
    visits = {IP: 60.0}
    server.visits = lambda: visits
    assert shown()[0] == text
    # Nor does the first phone, which has been using this link for a while.
    visits[server.shown] = 40.0
    assert shown()[0] == text
    firewall.state = "blocked"
    assert "is blocking this copy" in shown()[0]
    # Certificate. Arriving by name proves that the lookup and the firewall are fine.
    visits[server.shown] = 70.0
    assert shown() == normal
    for trouble, expected in (
        ("refused", "does not trust its certificate"),
        ("bypassed", "past a certificate warning, so its connection is not protected"),
        ("unfinished", "did not finish connecting"),
    ):
        server.trouble = lambda trouble=trouble: (trouble, server.shown)
        text, fix = shown()
        assert expected in text and "do both steps on it" in text and not fix
        # The certificate on screen belongs to the other link.
        server.trouble = lambda trouble=trouble: (trouble, IP)
        text, fix = shown()
        assert IP in text and "Switch to that link" in text and not fix
    server.trouble = lambda: None
    assert shown() == normal


def test_the_qr_returns_when_the_name_is_announced_after_all(phone_panel):
    panel, server = phone_panel, phone_panel.server
    panel.tick()
    assert panel.qr.cget("image")
    server.discovery_error = True
    panel.tick()
    assert not panel.qr.cget("image") and "tries again" in panel.help.cget("text")
    assert panel.pairbtn.cget("state") == "disabled"
    server.discovery_error = False
    panel.tick()
    assert panel.qr.cget("image") and not panel.qr.cget("text")
    assert panel.pairbtn.cget("state") == "normal"


def test_a_visit_only_excuses_the_firewall_reading_it_met(phone_panel, firewall):
    panel, visits = phone_panel, {}
    panel.server.visits = lambda: visits
    firewall.state = "missing"

    def warned():
        panel.tick()
        assert not panel.tick_error
        return bool(panel.fixbtn.winfo_manager())

    assert warned()
    visits["test"] = 5.0
    assert not warned()
    # That was another PC, as its first question shows. It says nothing about phones.
    visits.clear()
    assert warned()
    visits["test"] = 6.0
    assert not warned()
    firewall.state = "blocked"
    panel.tick()
    assert "is blocking" in panel.help.cget("text") and panel.fixbtn.winfo_manager()
    # The help window opens once, and closes by itself when Windows allows phones.
    panel.fix_firewall()
    first = panel.firewall_help
    first.withdraw()
    panel.fix_firewall()
    assert panel.firewall_help is first
    first.withdraw()
    firewall.state = "open"
    panel.tick()
    assert not first.winfo_exists() and panel.firewall_help is None


def test_setup_window_follows_each_phone_separately(phone_panel, firewall):
    panel = phone_panel
    panel.ip = "127.0.0.1"
    panel.open_or_setup()
    window = panel.setup_window
    window.withdraw()

    def shown():
        window.show_progress()
        return window.progress.cget("text")

    try:
        assert "Waiting for your phone" in shown() and "Safari" in shown()
        firewall.state = "missing"
        assert "Fix firewall" in shown()
        # Chrome on iPhone saves the file, but iPhone then never offers to install it.
        window.download.wrong_browser = True
        assert "Copy the address it shows into Safari" in shown()
        window.download.reached = True
        assert "has the certificate" in shown() and panel.phone_reached
        # The main window must not send the user elsewhere during the setup.
        panel.tick()
        assert "has not opened the dock link" not in panel.help.cget("text")
        # The next phone starts from the beginning.
        firewall.state = "open"
        window.retry.invoke()
        assert "Waiting for your phone" in shown()
    finally:
        window.destroy()


def test_setup_window_explains_the_older_certificate(phone_panel):
    panel = phone_panel
    panel.ip = "127.0.0.1"
    certificates(panel.store.folder, panel.ip)
    panel.open_or_setup()
    window = panel.setup_window
    window.withdraw()
    try:
        assert "choose New phone" in window.progress.cget("text")
        window.start(None)
        window.show_progress()
        assert "choose New phone" not in window.progress.cget("text")
    finally:
        window.destroy()


WLAN = ("Wi-Fi    192.168.20.9", "192.168.20.9")
WLAN_KEY = "c" * 32 + ":" + "d" * 32


@pytest.fixture
def desk(tmp_path, monkeypatch, tk_app):
    """A panel whose adapters, networks and servers the test controls."""
    state = SimpleNamespace(
        store=Store(tmp_path),
        online=dict([LOCAL_ONLY, ETH]),
        keys={IP: KEY},
        starts=[],
        refused=0,
        asleep=100.0,
    )
    ca = certificates(tmp_path, phone_name(tmp_path))[0]
    for address in (IP, WLAN[1], NEW[1]):
        certificates(tmp_path, address)

    def create(_store, ip, stable=False, known=(), **_):
        server = running()
        if state.refused:
            # Windows still checks a new address for duplicates and refuses to use it.
            state.refused -= 1
            server.started, server.run = False, lambda: None
        state.starts.append((ip, stable, list(known)))
        return server, f"https://{'test.local' if stable else ip}:8765", ca

    monkeypatch.setattr(desktop, "addresses", lambda: dict(state.online))
    monkeypatch.setattr(desktop, "network_keys", lambda: dict(state.keys))
    monkeypatch.setattr(desktop, "slept", lambda: state.asleep)
    monkeypatch.setattr(desktop, "Store", lambda: state.store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    monkeypatch.setattr(desktop, "create_server", create)
    monkeypatch.setattr(desktop, "port_in_use", lambda _ip: False)
    monkeypatch.setattr(desktop.messagebox, "askokcancel", lambda *_a, **_k: True)
    monkeypatch.setattr(desktop.messagebox, "showinfo", lambda *_a, **_k: None)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()

    def build():
        state.panel = desktop.Panel(root)
        return state.panel

    def move(online, keys):
        state.online, state.keys = dict([LOCAL_ONLY, *online]), keys
        state.panel.refresh_networks(desktop.addresses())

    state.build, state.move = build, move
    yield state
    state.panel.stop()
    root.destroy()
    del state.panel
    gc.collect()


def test_a_refused_start_is_tried_again_without_pressing_connect(desk):
    remember_connection(desk.store.folder, *ETH, KEY)
    desk.refused = 2
    panel = desk.build()
    for attempt in (1, 2):
        panel.thread.join(2)
        panel.tick()
        assert panel.status.cget("text") == "Server stopped. Retrying…"
        assert panel.pairbtn.cget("state") == "disabled"
        assert len(desk.starts) == attempt
        panel.refresh_networks(desktop.addresses())
    panel.tick()
    assert len(desk.starts) == 3 and panel.status.cget("text") == panel.url
    # A server that runs is left alone.
    panel.refresh_networks(desktop.addresses())
    assert len(desk.starts) == 3


def test_any_error_while_starting_is_shown_and_tried_again(desk, monkeypatch):
    remember_connection(desk.store.folder, *ETH, KEY)
    with monkeypatch.context() as patch:
        # For example a certificate file with one wrong byte.
        error = x509.InvalidVersion("3 is not a valid X509 version", 3)
        patch.setattr(desktop, "create_server", Mock(side_effect=error))
        panel = desk.build()
        assert panel.status.cget("text") == "Could not start. Retrying…"
        assert panel.server is None and panel.pairbtn.cget("state") == "disabled"
    panel.refresh_networks(desktop.addresses())
    panel.tick()
    assert panel.server and panel.status.cget("text") == panel.url


def test_panel_starts_afresh_after_sleep_or_a_closed_port(desk, monkeypatch):
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    first = panel.server
    first.config.app.state.live.frameview.enabled = False
    first.config.app.state.live.frameview.target = (7, "Game.exe")
    panel.tick()
    assert len(desk.starts) == 1
    # A window that hangs for a while is not a PC that slept.
    panel.last_view -= 60
    panel.next_scan = 0
    panel.tick()
    assert len(desk.starts) == 1
    # Windows can fail to list its adapters while it wakes up. Do not forget the sleep.
    desk.asleep += 60
    with monkeypatch.context() as patch:
        for error in (OSError, RuntimeError):
            patch.setattr(desktop, "addresses", Mock(side_effect=error))
            panel.tick()
            assert len(desk.starts) == 1 and not panel.tick_error
    panel.tick()
    second = panel.server
    assert first.should_exit is True and second is not first
    # The choices for this session belong to the user, not to one server.
    frames = second.config.app.state.live.frameview
    assert (frames.enabled, frames.target) == (False, (7, "Game.exe"))
    second.servers[0].sockets[0].fileno = lambda: -1
    panel.next_scan = 0
    panel.tick()
    assert second.should_exit is True and panel.server is not second
    panel.next_scan = 0
    panel.tick()
    assert len(desk.starts) == 3


def test_nothing_starts_on_a_network_that_windows_has_not_named(desk):
    """The PC can wake up elsewhere, with the same address on the same adapter."""
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    desk.keys = {}
    # A running server survives a short doubt.
    panel.refresh_networks(desktop.addresses())
    assert panel.server and len(desk.starts) == 1
    desk.asleep += 60
    panel.tick()
    assert panel.server is None and len(desk.starts) == 1
    desk.keys = {IP: "e" * 32 + ":" + "f" * 32}
    panel.refresh_networks(desktop.addresses())
    assert panel.server is None and len(desk.starts) == 1
    desk.keys = {IP: KEY}
    panel.refresh_networks(desktop.addresses())
    assert len(desk.starts) == 2


def test_panel_starts_afresh_after_a_standby_that_windows_does_not_count(desk):
    """Modern Standby freezes apps for hours without counting as sleep."""
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    first = panel.server
    panel.last_view -= 3600
    panel.tick()
    assert first.should_exit is True and len(desk.starts) == 2
    panel.tick()
    assert len(desk.starts) == 2


def test_sleep_is_measured_and_not_guessed():
    before = desktop.slept()
    time.sleep(0.3)
    assert abs(desktop.slept() - before) < 0.2


def test_the_pc_stays_awake_only_while_a_phone_shows_the_dock(desk, monkeypatch):
    held = []
    monkeypatch.setattr(desktop, "hold_awake", held.append)
    monkeypatch.setattr(desktop.psutil, "sensors_battery", lambda: None)
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    live = panel.server.config.app.state.live
    live.values = {}

    def seen(seconds):
        panel.phone_seen = live.phone_seen = time.monotonic() - seconds
        panel.tick()
        return held[-1]

    # Off until the user wants it.
    assert seen(0) is False
    panel.stay.set(True)
    panel.save_stay()
    assert Store(desk.store.folder).cfg["stay_awake"] is True
    assert seen(0) and seen(60) and not seen(121)
    # Windows forgets the request when somebody closes the lid, so keep asking.
    assert seen(0)
    held.clear()
    panel.tick()
    assert held == [True]
    # A new server has not met the phone yet. That is no reason to fall asleep.
    desk.asleep += 60
    panel.tick()
    live = panel.server.config.app.state.live
    live.values = {}
    panel.tick()
    assert len(desk.starts) == 2 and held[-1] is True
    # A battery is not drained. A plug that is loose for a moment changes nothing.
    live.values = {"plugged": False, "battery": 30}
    assert seen(0)
    live.values = {"plugged": False, "battery": 29}
    live.phone_seen = time.monotonic()
    panel.tick()
    assert held[-1] is True
    panel.phone_seen -= 121
    panel.tick()
    assert held[-1] is False
    live.values = {"plugged": True, "battery": 29}
    assert seen(0)
    # Without a network there is no server to ask.
    desk.move([], {})
    panel.phone_seen -= 121
    panel.tick()
    assert panel.server is None and held[-1] is False and not panel.tick_error


def test_the_stay_awake_box_explains_the_lid_of_a_laptop(desk, monkeypatch):
    asked, opened = [], []
    battery = []
    monkeypatch.setattr(desktop.psutil, "sensors_battery", lambda: battery)
    monkeypatch.setattr(
        desktop.messagebox,
        "askyesno",
        lambda _title, text, **_: asked.append(text) or len(asked) > 1,
    )
    monkeypatch.setattr(
        desktop.os, "startfile", lambda *a, **k: opened.append((a, k)), raising=False
    )
    panel = desk.build()

    def choose(on):
        panel.stay.set(on)
        panel.save_stay()

    choose(True)
    assert not asked  # A desktop PC has no lid.
    battery.append("battery")
    choose(False)
    assert not asked
    choose(True)
    assert "Closing the lid" in asked[0] and not opened
    choose(True)
    assert opened == [(("control.exe",), {"arguments": desktop.LID})]
    # A locked file changes nothing.
    monkeypatch.setattr(
        desk.store, "update_settings", Mock(side_effect=PermissionError)
    )
    monkeypatch.setattr(desktop.messagebox, "showerror", lambda *_a, **_k: None)
    choose(False)
    assert panel.stay.get() is True and len(asked) == 2


def test_a_paired_pc_is_listed_and_cannot_get_permissions(desk, monkeypatch):
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    told = []
    monkeypatch.setattr(
        desktop.messagebox, "showinfo", lambda _title, text, **_: told.append(text)
    )
    code = desk.store.issue(WATCH)
    panel.tick()
    # These digits are of no use on a phone.
    assert code[:4] not in panel.code.cget("text")
    assert "Other PCs" in panel.expiry.cget("text")
    assert desk.store.redeem(code, "Desk", True)
    panel.tick()
    assert "Desk  ·  Another PC" in panel.devices.get(0)
    panel.devices.selection_set(0)
    assert panel.edit_permissions() is None and "another PC" in told[0]


def test_windows_gets_and_loses_the_request_to_stay_awake():
    current = ctypes.windll.kernel32.SetThreadExecutionState
    desktop.hold_awake(True)
    assert current(0x80000001) & 0xFFFFFFFF == 0x80000001
    desktop.hold_awake(False)
    assert current(0x80000000) & 0xFFFFFFFF == 0x80000000


def test_panel_moves_between_confirmed_networks_by_itself(desk):
    """Unplugging the cable must not need a click on the PC."""
    remember_connection(desk.store.folder, *WLAN, WLAN_KEY, others=[(*ETH, KEY)])
    panel = desk.build()
    # Wi-Fi was used last, but only the cable is connected now.
    assert desk.starts == [(IP, True, [WLAN[1]])]
    assert panel.network.get() == ETH[0]
    desk.move([WLAN], {WLAN[1]: WLAN_KEY})
    assert desk.starts[1:] == [(WLAN[1], True, [IP])]
    assert panel.network.get() == WLAN[0]
    # Both at once: stay on the one that was chosen with Connect.
    for _ in range(3):
        desk.move([ETH, WLAN], {IP: KEY, WLAN[1]: WLAN_KEY})
    assert len(desk.starts) == 2
    # A network that was never confirmed gets nothing.
    desk.move([WLAN], {WLAN[1]: "e" * 32 + ":" + "f" * 32})
    assert panel.server is None and "Waiting" in panel.status.cget("text")
    desk.move([ETH], {IP: KEY})
    assert desk.starts[2:] == [(IP, True, [WLAN[1]])]


def test_panel_returns_to_the_chosen_network(desk):
    """An address link needs the cable, so Wi-Fi is only a stopgap."""
    remember_connection(
        desk.store.folder, *ETH, KEY, others=[(*WLAN, WLAN_KEY)], stable=False
    )
    both = {IP: KEY, WLAN[1]: WLAN_KEY}
    panel = desk.build()
    desk.move([WLAN], {WLAN[1]: WLAN_KEY})
    assert [start[0] for start in desk.starts] == [IP, WLAN[1]]
    # The cable shows up for a moment only. Do not cut off the phones for that.
    desk.move([ETH, WLAN], both)
    desk.move([WLAN], {WLAN[1]: WLAN_KEY})
    assert len(desk.starts) == 2
    desk.move([ETH, WLAN], both)
    desk.move([ETH, WLAN], both)
    assert [start[0] for start in desk.starts] == [IP, WLAN[1], IP]
    assert panel.network.get() == ETH[0]
    # The router gave the cable a new address in the meantime.
    desk.move([WLAN], {WLAN[1]: WLAN_KEY})
    for _ in range(2):
        desk.move([NEW, WLAN], {NEW[1]: KEY, WLAN[1]: WLAN_KEY})
    assert desk.starts[-1][0] == NEW[1]


def test_windows_says_when_phones_cannot_connect_for_a_while(desk):
    remember_connection(desk.store.folder, *ETH, KEY)
    panel = desk.build()
    tray = panel.tray
    desk.move([], {})
    panel.update_view()
    panel.waiting -= 29
    panel.update_view()
    tray.notify.assert_not_called()
    panel.waiting -= 2
    for _ in range(3):
        panel.update_view()
    tray.notify.assert_called_once()
    text, title = tray.notify.call_args.args
    # Windows cuts off anything longer.
    assert "press Connect" in text and len(text) < 256 and len(title) < 64
    assert "Waiting" in tray.title

    # A laptop that wakes up at the same place several times a day says it once.
    desk.asleep += 3600
    panel.update_view()
    tray.notify.assert_called_once()
    tray.remove_notification.assert_not_called()
    assert "Waiting" in tray.title

    desk.move([ETH], {IP: KEY})
    panel.update_view()
    tray.remove_notification.assert_called_once()
    assert tray.title == "H.A.L.O."

    # After sleep the network gets its time again before the next message.
    desk.move([], {})
    panel.update_view()
    panel.waiting -= 31
    desk.asleep += 3600
    panel.update_view()
    tray.notify.assert_called_once()
    panel.waiting -= 31
    panel.update_view()
    assert tray.notify.call_count == 2


def test_a_click_on_the_windows_message_opens_the_window():
    opened = []
    entry = desktop.pystray.MenuItem("Open", lambda: opened.append(1), default=True)
    icon = desktop.Tray("HALO", menu=desktop.pystray.Menu(entry))
    icon.update_menu()

    def windows_says(event):
        icon._message_handlers[0x40B](0, event)
        return len(opened)

    # The message appears, is taken back, or fades away unseen.
    assert [windows_says(event) for event in (0x402, 0x403, 0x404)] == [0, 0, 0]
    # A click on the message, and one on the icon itself.
    assert [windows_says(event) for event in (0x405, 0x202)] == [1, 2]


def test_the_tray_icon_does_not_stop_windows_from_shutting_down():
    left = []
    icon = desktop.Tray("HALO", leave=lambda: left.append(1))

    def windows_says(message, sure=0):
        return int(icon._message_handlers[message](sure, 0) or 0)

    # Windows asks first. No would keep the PC on.
    assert windows_says(0x11) == 1 and not left
    # Another program was in the way, so everything goes on.
    assert windows_says(0x16) == 0 and not left
    assert windows_says(0x16, 1) == 0 and left == [1]


def test_the_program_ends_in_order_before_windows_ends_it(phone_panel, monkeypatch):
    root, closed = phone_panel.root, []
    with monkeypatch.context() as patch:
        patch.setattr(root, "after", lambda _delay, fn: fn())
        patch.setattr(root, "destroy", lambda: closed.append(1))
        phone_panel.end_session()
    assert closed and phone_panel.ended.is_set()
    assert phone_panel.server.should_exit is True and not phone_panel.thread.is_alive()


def test_connect_remembers_every_confirmed_network(desk):
    folder = desk.store.folder
    remember_connection(folder, *ETH, KEY)
    panel = desk.build()
    desk.online, desk.keys = (
        dict([LOCAL_ONLY, ETH, WLAN]),
        {IP: KEY, WLAN[1]: WLAN_KEY},
    )
    panel.network.set(WLAN[0])
    panel.connect()
    assert preference(folder) == (*WLAN, WLAN_KEY, True)
    assert other_networks(folder) == [(*ETH, KEY)]
    # The address link follows the same networks, and stays the chosen one.
    panel.follow.set(False)
    panel.connect()
    assert desk.starts[-1] == (WLAN[1], False, [IP])
    assert preference(folder) == (*WLAN, WLAN_KEY, False)
    assert other_networks(folder) == [(*ETH, KEY)]
    panel.network.set(LOCAL)
    panel.connect()
    assert saved_connection(folder) == LOCAL_ONLY and other_networks(folder) == []


def test_a_network_used_only_once_is_never_joined_again(desk):
    """Connecting in a hotel without Remember must not make H.A.L.O. serve there later."""
    hotel = ("Wi-Fi    192.168.20.77", "192.168.20.77")
    hotel_key = "1" * 32 + ":" + "2" * 32
    certificates(desk.store.folder, hotel[1])
    panel = desk.build()
    desk.online, desk.keys = dict([LOCAL_ONLY, hotel]), {hotel[1]: hotel_key}
    panel.network.set(hotel[0])
    panel.remember.set(False)
    panel.connect()
    assert desk.starts[-1][0] == hotel[1]
    # At home, with Remember.
    desk.online, desk.keys = dict([LOCAL_ONLY, ETH]), {IP: KEY}
    panel.network.set(ETH[0])
    panel.remember.set(True)
    panel.connect()
    assert other_networks(desk.store.folder) == []
    before = len(desk.starts)
    desk.move([hotel], {hotel[1]: hotel_key})
    assert len(desk.starts) == before and panel.server is None


def test_damaged_network_list_is_ignored(tmp_path):
    certificates(tmp_path, phone_name(tmp_path))
    remember_connection(tmp_path, *ETH, KEY, others=[(*WLAN, WLAN_KEY)])
    assert other_networks(tmp_path) == [(*WLAN, WLAN_KEY)]
    path = tmp_path / "connection.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    for others in (
        None,
        5,
        [1],
        [["Wi-Fi    8.8.8.8", "8.8.8.8", KEY]],
        [["Wi-Fi", WLAN[1], KEY]],
        [[*WLAN, "short"]],
        [[*WLAN, None]],
    ):
        path.write_text(json.dumps({**saved, "others": others}), encoding="utf-8")
        assert other_networks(tmp_path) == []
        assert preference(tmp_path) == (*ETH, KEY, True)


def test_address_link_follows_a_new_address_and_says_so(desk):
    remember_connection(desk.store.folder, *ETH, KEY, stable=False)
    panel = desk.build()
    assert desk.starts == [(IP, False, [])]
    assert "address of this PC changed" not in panel.help.cget("text")
    # The box shows the link in use, so pressing Connect again does not switch it.
    assert not panel.follow.get()
    panel.tick()
    # Windows refuses the new address at first. The note must survive that.
    desk.refused = 1
    desk.move([NEW], {NEW[1]: KEY})
    panel.thread.join(2)
    panel.tick()
    desk.move([NEW], {NEW[1]: KEY})
    assert desk.starts[1:] == [(NEW[1], False, [])] * 2
    assert "address of this PC changed" in panel.help.cget("text")
    # Later restarts are not about a new address.
    panel.tick()
    desk.asleep += 60
    panel.tick()
    assert len(desk.starts) == 4
    assert "address of this PC changed" not in panel.help.cget("text")


@pytest.mark.parametrize("state", ["missing", "blocked", "shields"])
def test_firewall_help_leaves_every_change_to_windows_and_the_user(
    tk_app, monkeypatch, state
):
    opened, copied, asked = [], [], []
    monkeypatch.setattr(desktop.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(desktop, "fix_command", lambda: "example command")
    monkeypatch.setattr(desktop, "allow", lambda: asked.append(1))
    monkeypatch.setattr(desktop.FirewallHelp, "clipboard_clear", lambda _s: None)
    monkeypatch.setattr(
        desktop.FirewallHelp, "clipboard_append", lambda _s, text: copied.append(text)
    )
    window = desktop.FirewallHelp(tk_app, state)
    window.withdraw()

    def refuse():
        raise desktop.pywintypes.error(1223, "ShellExecuteEx", "Cancelled by the user")

    try:
        # Opening the window alone changes and asks nothing.
        assert not (opened or copied or asked)
        for button in window.buttons:
            button.invoke()
        if state == "shields":
            assert opened == ["windowsdefender://network"] and not (copied or asked)
        else:
            assert copied == ["example command"] and asked == [1] and not opened
            monkeypatch.setattr(desktop, "allow", refuse)
            window.buttons[0].invoke()
            assert "Nothing was changed" in window.note.cget("text")
    finally:
        window.destroy()


def test_the_first_start_suggests_the_way_to_the_router(tmp_path, monkeypatch, tk_app):
    """The first press on Connect has to work, and still work after a restart."""
    store = Store(tmp_path)
    ca = tmp_path / "tls" / "test.local" / "HALO-Root.cer"
    starts = []

    def create(_store, ip, **_):
        starts.append(ip)
        if ip != LOCAL_ONLY[1]:
            for name in (IP, phone_name(tmp_path)):
                certificates(tmp_path, name)
            return running(), "https://test.local:8765", ca
        return running(), "http://127.0.0.1:8765", None

    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY, WLAN, ETH]))
    monkeypatch.setattr(desktop, "network_keys", lambda: {IP: KEY})
    monkeypatch.setattr(desktop, "home_adapter", lambda _networks: ETH[0])
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop, "Tray", lambda *args, **kwargs: Mock())
    monkeypatch.setattr(desktop, "create_server", create)
    monkeypatch.setattr(desktop.messagebox, "askokcancel", lambda *_a, **_k: True)
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    panel = desktop.Panel(root)
    try:
        # It is only a suggestion. Nothing is open to the network before Connect.
        assert starts == [LOCAL_ONLY[1]] and panel.network.get() == ETH[0]
        assert panel.remember.get() and "press Connect" in panel.help.cget("text")
        panel.connect()
        assert starts[-1] == IP and saved_connection(tmp_path) == ETH
        panel.stop()
        root.destroy()
        # Somebody who went back to this PC only is not asked to change that again.
        remember_connection(tmp_path, *LOCAL_ONLY)
        root = desktop.tk.Toplevel(tk_app)
        root.withdraw()
        panel = desktop.Panel(root)
        assert panel.network.get() == LOCAL and not panel.remember.get()
    finally:
        panel.stop()
        root.destroy()
    del panel, root
    gc.collect()


def test_the_way_to_the_router_is_a_cable_or_wifi(monkeypatch):
    def named(ip, adapter):
        return SimpleNamespace(
            canonical_name=ip,
            i_p_information=SimpleNamespace(
                network_adapter=SimpleNamespace(network_adapter_id=adapter)
            ),
        )

    def suggested(kind, adapter):
        way = SimpleNamespace(iana_interface_type=kind, network_adapter_id=adapter)
        windows = SimpleNamespace(
            get_internet_connection_profile=lambda: SimpleNamespace(
                network_adapter=way
            ),
            get_host_names=lambda: [
                SimpleNamespace(canonical_name="my-pc", i_p_information=None),
                named("fe80::1", "cable"),
                named(ETH[1], "cable"),
                named("172.17.0.1", "virtual"),
            ],
        )
        monkeypatch.setattr(discovery, "NetworkInformation", windows)
        return discovery.home_adapter(dict([LOCAL_ONLY, WLAN, ETH]))

    assert suggested(6, "cable") == ETH[0]
    # The list has no entry for this adapter, for example because it just came up.
    assert suggested(71, "new") is None
    # A phone in the same room cannot come in through a VPN.
    assert suggested(131, "cable") is None
    monkeypatch.setattr(
        discovery,
        "NetworkInformation",
        SimpleNamespace(get_internet_connection_profile=lambda: None),
    )
    assert discovery.home_adapter(dict([LOCAL_ONLY, ETH])) is None


def test_closing_the_window_says_once_that_phones_stay_connected(desk):
    panel = desk.build()
    panel.hide()
    assert "Stop & quit" in panel.tray.notify.call_args.args[0]
    panel.hide()
    assert panel.tray.notify.call_count == 1
    # Also after the next start.
    assert Store(desk.store.folder).cfg["knows_tray"] is True


@pytest.mark.parametrize(
    ("tray", "target", "shown"),
    [(False, LOCAL, None), (True, ETH[0], False), (True, LOCAL, True)],
)
def test_a_start_with_windows_stays_in_the_tray(
    tmp_path, monkeypatch, tray, target, shown
):
    root = Mock()
    monkeypatch.setattr(desktop, "DATA", tmp_path)
    monkeypatch.setattr(desktop, "RotatingFileHandler", Mock())
    monkeypatch.setattr(desktop.logging, "basicConfig", Mock())
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(desktop, "ctypes", Mock())
    monkeypatch.setattr(desktop, "Instance", lambda _folder: Mock(first=True))
    monkeypatch.setattr(desktop, "fit_text", Mock())
    monkeypatch.setattr(
        desktop, "Panel", lambda *_a: SimpleNamespace(target=target, serve=None)
    )
    monkeypatch.setattr(desktop.tk, "Tk", lambda: root)
    desktop.main(tray=tray)
    assert root.mainloop.called and root.withdraw.called is tray
    if tray:
        # As long as no phone can connect, there is something to do in the window.
        assert root.deiconify.called is shown


@pytest.mark.parametrize(
    ("percent", "height"), [(100, 768), (125, 1080), (150, 1080), (200, 1440)]
)
def test_the_window_fits_above_the_taskbar(
    desk, tk_app, firewall, monkeypatch, percent, height
):
    room = height - 48 * percent // 100
    monkeypatch.setattr(desktop, "work_area", lambda _window: (0, 0, 1366, room))
    before, scale = tk_app.tk.call("tk", "scaling"), 4 / 3 * percent / 100
    tk_app.tk.call("tk", "scaling", scale)
    try:
        desktop.fit_text(tk_app)
        remember_connection(desk.store.folder, *ETH, KEY)
        panel = desk.build()

        def fits():
            panel.tick()
            panel.root.update_idletasks()
            assert not panel.tick_error
            return panel.root.winfo_reqheight() + 29 * scale <= room

        # The longest hint, and the one with a button.
        panel.phone_reached = time.monotonic()
        assert fits() and "clear Stable phone link" in panel.help.cget("text")
        firewall.state = "blocked"
        assert fits() and panel.fixbtn.winfo_manager()
    finally:
        tk_app.tk.call("tk", "scaling", before)


def test_rows_of_lists_are_as_high_as_their_text(tk_app):
    text = font.nametofont("TkDefaultFont", tk_app)
    size, scale = text.cget("size"), tk_app.tk.call("tk", "scaling")
    text.configure(size=-24)  # What Windows sets at 200 %.
    try:
        desktop.fit_text(tk_app)
        row = ttk.Style(tk_app).lookup("Treeview", "rowheight")
        assert int(str(row)) > text.metrics("linespace") > 20
    finally:
        text.configure(size=size)
        tk_app.tk.call("tk", "scaling", scale)


def test_a_window_that_grows_stays_above_the_taskbar(monkeypatch):
    monkeypatch.setattr(desktop, "work_area", lambda _window: (0, 0, 1920, 1000))
    moves = []

    def sized(height, top):
        # Windows reports the inside of the window. The title bar is 40 pixels high.
        window.winfo_y, window.winfo_rooty = lambda: top, lambda: top + 40
        desktop.stay_on_screen(SimpleNamespace(widget=window, height=height))
        return moves[-1:]

    window = SimpleNamespace(geometry=moves.append, winfo_x=lambda: 200)
    assert sized(800, 100) == []
    assert sized(900, 100) == ["+200+48"]
    # The user may move it wherever they like.
    assert sized(900, 300) == ["+200+48"] and len(moves) == 1
    # The title bar never leaves the screen.
    assert sized(1200, 100) == ["+200+0"]


def test_port_conflict_names_the_other_program(phone_panel, monkeypatch):
    panel = phone_panel
    monkeypatch.setattr(desktop, "port_in_use", lambda _ip: True)
    for path, expected in (
        (r"D:\\Old\\HALO\\HALO.exe", r"running from D:\\Old\\HALO"),
        (r"C:\\Tools\\other.exe", "other.exe is using it"),
        (None, "Check the tray"),
        (os.path.expanduser(r"~\\HALO.exe"), "Another copy of H.A.L.O."),
        (
            os.path.dirname(os.path.expanduser("~")) + r"\\Somebody\\HALO.exe",
            "for another person on this PC",
        ),
    ):
        monkeypatch.setattr(desktop, "port_owner", lambda _ip, path=path: path)
        panel.stopped()
        assert expected in panel.help.cget("text")
        assert panel.pairbtn.cget("state") == "disabled"


def test_port_owner_is_the_listening_program():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        assert port_owner("127.0.0.1", port) == psutil.Process().exe()
    assert port_owner("127.0.0.1", port) is None


def test_second_launch_opens_the_running_window(phone_panel):
    phone_panel.show = Mock()
    phone_panel.tick()
    assert not phone_panel.show.called
    phone_panel.instance.requested = lambda: True
    phone_panel.tick()
    phone_panel.show.assert_called_once()


def test_an_installer_ends_the_running_program(phone_panel):
    phone_panel.show, phone_panel.quit = Mock(), Mock()
    phone_panel.instance.requested = lambda: "quit"
    phone_panel.tick()
    phone_panel.quit.assert_called_once()
    assert not phone_panel.show.called


def test_virtual_machine_adapters_are_listed_last(monkeypatch):
    def adapter(ip):
        return [SimpleNamespace(family=socket.AF_INET, address=ip)]

    names = {
        "VMware Network Adapter VMnet1": adapter("192.168.64.1"),
        "vEthernet (WSL)": adapter("172.17.0.1"),
        "Wi-Fi": adapter("192.168.20.7"),
    }
    monkeypatch.setattr(host.psutil, "net_if_addrs", lambda: names)
    monkeypatch.setattr(
        host.psutil,
        "net_if_stats",
        lambda: {name: SimpleNamespace(isup=True) for name in names},
    )
    assert list(host.addresses().values()) == [
        "127.0.0.1",
        "192.168.20.7",
        "192.168.64.1",
        "172.17.0.1",
    ]
