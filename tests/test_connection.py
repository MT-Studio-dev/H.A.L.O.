"""Exercise desk network changes without touching any real adapter or Windows action."""

import gc
import json
import socket
import sqlite3
import threading
import weakref
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from agent import VERSION, desktop, host
from agent.discovery import current_address, phone_name
from agent.host import (
    LOCAL,
    certificates,
    choose_connection,
    port_in_use,
    port_owner,
    preference,
    remember_connection,
    saved_connection,
)
from agent.store import Store

LOCAL_ONLY = (LOCAL, "127.0.0.1")
IP = "192.168.20.5"
ETH = ("Ethernet    " + IP, IP)
WIFI = ("Wi-Fi    " + IP, IP)
KEY = "a" * 32 + ":" + "b" * 32
NEW = ("Ethernet    192.168.20.18", "192.168.20.18")


def double(**values):
    """A running server that no phone has contacted yet."""
    return Mock(
        **{"started": True, "arrived": 0.0, "trusted": 0.0, "refused": 0.0, **values}
    )


@pytest.fixture(autouse=True)
def firewall(monkeypatch):
    """Never read this PC's real firewall from a panel test."""
    check = Mock(state="open", public=False)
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
    assert preference(tmp_path) == (*ETH, KEY)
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


@pytest.fixture(scope="module")
def tk_app():
    # Tk expects one interpreter on the UI thread. Give each test its own window.
    app = desktop.tk.Tk()
    app.withdraw()
    yield app
    app.destroy()
    del app
    gc.collect()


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
        phone_reached=False,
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
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
    workers = []

    def start(_store, ip, stable=False):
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
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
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
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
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
        start.assert_called_once_with(store, IP, stable=True)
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
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    monkeypatch.setattr(
        desktop, "port_in_use", lambda ip: port_in_use("127.0.0.1", port)
    )
    blocked = Mock(started=False)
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
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
    starts = []

    def start(_store, ip, stable=False):
        starts.append(ip)
        return double(discovery_error=False), "https://test:8765", None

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
        root.destroy()
    del panel, root
    gc.collect()


def test_panel_keeps_refreshing_after_an_error(tmp_path, monkeypatch, tk_app):
    store = Store(tmp_path)
    certificates(tmp_path, IP)
    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY]))
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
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
    server = double(discovery_error=False)
    stop = threading.Event()
    server.run = lambda: stop.wait(20)
    monkeypatch.setattr(desktop, "addresses", lambda: dict([LOCAL_ONLY, ETH]))
    monkeypatch.setattr(desktop, "network_keys", lambda: {IP: KEY})
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
    monkeypatch.setattr(
        desktop, "create_server", lambda *_a, **_k: (server, "https://test:8765", ca)
    )
    root = desktop.tk.Toplevel(tk_app)
    root.withdraw()
    panel = desktop.Panel(root, instance=Mock(requested=lambda: False))
    yield panel
    stop.set()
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
    assert "Set up phone once" in normal[0] and not normal[1]
    assert firewall.poll.call_args.args == (IP, [(6, 8765), (17, 5353)])
    # Network access
    firewall.state = "missing"
    text, fix = shown()
    assert "no rule for this copy" in text and fix
    firewall.state = "open"
    assert shown() == normal
    # Address lookup. The phone downloaded the certificate from the numeric address.
    panel.phone_reached = True
    text, fix = shown()
    assert "blocks local names" in text and not fix
    firewall.state = "blocked"
    assert "is blocking this copy" in shown()[0]
    # Certificate. Arriving proves that neither the lookup nor the firewall is at fault.
    server.arrived = server.refused = 10.0
    text, fix = shown()
    assert "refused its certificate" in text and not fix
    server.trusted = 11.0
    assert shown() == normal


def test_setup_window_checks_its_own_port_and_reports_the_phone(phone_panel, firewall):
    panel = phone_panel
    panel.ip = "127.0.0.1"
    panel.open_or_setup()
    window = panel.setup_window
    window.withdraw()
    try:
        assert "Waiting for your phone" in window.progress.cget("text")
        panel.check_phone_access()
        assert (6, desktop.SETUP_PORT) in firewall.poll.call_args.args[1]
        firewall.state = "missing"
        window.show_progress()
        assert "Fix firewall" in window.progress.cget("text")
        window.download.reached = True
        window.show_progress()
        assert "reached this PC" in window.progress.cget("text")
        assert panel.phone_reached
    finally:
        window.destroy()


@pytest.mark.parametrize("state", ["missing", "blocked", "shields"])
@pytest.mark.parametrize("public", [True, False])
def test_firewall_help_only_copies_a_command(tk_app, monkeypatch, state, public):
    opened = []
    monkeypatch.setattr(desktop.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(desktop, "fix_command", lambda: "example command")
    copied = []
    monkeypatch.setattr(desktop.FirewallHelp, "clipboard_clear", lambda _s: None)
    monkeypatch.setattr(
        desktop.FirewallHelp, "clipboard_append", lambda _s, text: copied.append(text)
    )
    window = desktop.FirewallHelp(tk_app, state, public)
    window.withdraw()
    try:
        for button in window.buttons:
            button.invoke()
    finally:
        window.destroy()
    assert len(window.buttons) == 1 + public
    assert copied == ([] if state == "shields" else ["example command"])
    assert all(link.startswith(("ms-settings:", "windowsdefender:")) for link in opened)


def test_port_conflict_names_the_other_program(phone_panel, monkeypatch):
    panel = phone_panel
    monkeypatch.setattr(desktop, "port_in_use", lambda _ip: True)
    for path, expected in (
        (r"D:\\Old\\HALO\\HALO.exe", r"running from D:\\Old\\HALO"),
        (r"C:\\Tools\\other.exe", "other.exe is using it"),
        (None, "Check the tray"),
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
