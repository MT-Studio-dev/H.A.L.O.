"""Exercise desk network changes without touching any real adapter or Windows action."""

import gc
import json
import threading
from pathlib import Path
from unittest.mock import Mock

from agent import VERSION, desktop
from agent.host import (
    LOCAL,
    certificates,
    choose_connection,
    remember_connection,
    saved_connection,
)
from agent.store import Store

LOCAL_ONLY = (LOCAL, "127.0.0.1")
IP = "192.168.20.5"
ETH = ("Ethernet    " + IP, IP)
WIFI = ("Wi-Fi    " + IP, IP)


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


def test_panel_waits_for_original_adapter(tmp_path, monkeypatch):
    store = Store(tmp_path)
    ca = certificates(tmp_path, IP)[0]
    before = ca.read_bytes()
    offline = dict([LOCAL_ONLY, WIFI])
    online = dict([LOCAL_ONLY, ETH])
    monkeypatch.setattr(desktop, "addresses", lambda: offline)
    monkeypatch.setattr(desktop, "Store", lambda: store)
    monkeypatch.setattr(desktop.pystray, "Icon", lambda *args, **kwargs: Mock())
    server = Mock(started=True)
    stop = threading.Event()
    server.run = lambda: stop.wait(2)
    start = Mock(return_value=(server, f"https://{IP}:8765", ca))
    monkeypatch.setattr(desktop, "create_server", start)
    root = desktop.tk.Tk()
    root.withdraw()
    try:
        panel = desktop.Panel(root, IP, "Ethernet")
        assert not start.called
        assert "Waiting" in panel.status.cget("text")
        assert panel.pairbtn.cget("state") == "disabled"
        assert not panel.qr.cget("image")
        panel.refresh_networks(online)
        start.assert_called_once_with(store, IP)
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
