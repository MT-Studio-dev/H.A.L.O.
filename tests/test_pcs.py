"""One PC watches another over real HTTPS, with two separate data folders."""

import asyncio
import base64
import gzip
import json
import math
import socket
import ssl
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer
from types import SimpleNamespace

import httpx
import pytest
from websockets.sync.client import connect

from agent import desktop, host, pc_editor, pcs
from agent.host import certificates, tls_context
from agent.pc_editor import PcEditor
from agent.pcs import READINGS, add_pc, mark, pc_code, pc_link, read_code, watch_pcs
from agent.store import GRANTS, WATCH, Store

HERE, OTHER = "127.0.0.3", "127.0.0.2"
COLORS = (desktop.BG, desktop.PANEL, desktop.FG, desktop.MUTED, desktop.MINT)


def leaf(folder, address):
    text = certificates(folder, address)[1].read_text(encoding="ascii")
    return ssl.PEM_cert_to_DER_cert(text)


def agent(folder, address):
    """A PC with its own data folder. It can be switched off and on again."""
    store = Store(folder)
    with socket.socket() as probe:
        probe.bind((address, 0))
        port = probe.getsockname()[1]

    @contextmanager
    def running():
        server, link, running.ca = host.create_server(store, address, port)
        worker = threading.Thread(target=server.run, daemon=True)
        worker.start()
        try:
            running.live = live = server.config.app.state.live
            end = time.monotonic() + 12
            while not (server.started and live.stamp) and time.monotonic() < end:
                time.sleep(0.02)
            assert server.started and live.stamp
            running.server = server
            yield link
        finally:
            server.should_exit = True
            began = time.monotonic()
            worker.join(10)
            assert not worker.is_alive()
            running.took = time.monotonic() - began

    running.store = store
    running.code = lambda grants=WATCH: pc_code(
        store.issue(grants), leaf(folder, address)
    )
    return running


@pytest.fixture
def other(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "addresses", lambda: {"one": HERE, "two": OTHER})
    return agent(tmp_path / "other", OTHER)


@contextmanager
def impostor(folder, answer, shown=OTHER):
    """Something else that speaks HTTPS at the address of the other PC."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            length = int(self.headers.get("content-length") or 0)
            asked.append(self.rfile.read(length).decode())
            body, headers = answer(self)
            self.send_response(200)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        do_POST = do_GET

        def log_message(self, *_args):
            return

    class Plain(HTTPServer):
        def server_bind(self):
            # The original looks up a name for the address first, which takes seconds.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address

    asked = []
    with Plain((OTHER, 0), Handler) as server:
        context = tls_context(*certificates(folder, shown)[1:])
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"https://{OTHER}:{server.server_port}", asked
        finally:
            server.shutdown()
            worker.join(5)


def entry(link, certificate, token="secret"):
    text = base64.b64encode(certificate).decode()
    return {"link": link, "token": token, "certificate": text}


def watching(cfg, *steps):
    """Run the watcher and go through the steps while it works."""

    async def until(check, seconds=12):
        end = time.monotonic() + seconds
        while not check():
            assert time.monotonic() < end, data
            await asyncio.sleep(0.02)

    async def run():
        job = asyncio.create_task(watch_pcs(cfg, data, refresh=0.05, period=0.1))
        try:
            await until(lambda: "pcs" in data)
            for step in steps:
                await step(data, until)
        finally:
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
        assert data["pcs"] == {}

    data = {}
    asyncio.run(run())


def shows(name, state):
    async def step(data, until):
        await until(lambda: data["pcs"].get(name) == {"state": state})

    return step


def test_links_can_be_typed_the_short_way():
    full = "https://halo-1234abcd.local:8765"
    for text in (full, full + "/", " HALO-1234abcd.local ", "halo-1234abcd.local:8765"):
        assert pc_link(text) == full
    assert pc_link("192.168.1.20") == "https://192.168.1.20:8765"
    for bad in (
        "",
        "http://192.168.1.20:8765",
        "https://example.com",
        "https://user@192.168.1.20",
        "https://192.168.1.20:8765/api",
        "https://192.168.1.20:99999",
        "192.168.1.20:x",
        "192.168.1",
    ):
        with pytest.raises(ValueError, match="Enter the link"):
            pc_link(bad)


def test_codes_survive_typing_and_misread_letters():
    code = pc_code("48210730", b"certificate")
    name = mark(b"certificate")
    assert code.startswith("4821 0730 ") and code.replace(" ", "")[8:] == name
    assert len(name) == 16 and name != mark(b"Certificate")
    assert read_code(code) == ("48210730", name)
    misread = name.replace("O", "0").replace("I", "1").replace("B", "8").lower()
    assert read_code(f" 4821-0730 / {misread} ") == ("48210730", name)
    for bad in (
        "",
        "48210730",
        code[:-1],
        code + "A",
        code.replace("4821", "482O"),
        "9" * 24,
    ):
        with pytest.raises(ValueError, match="whole code"):
            read_code(bad)


def test_another_pc_is_paired_watched_and_noticed_when_it_is_gone(other):
    store = other.store
    with other() as link:
        code = other.code()
        wrong = f"{(int(code[:4]) + 1) % 10000:04}" + code[4:]
        with pytest.raises(ValueError, match="no longer valid"):
            add_pc(link, wrong, "Desk")
        name, pc = add_pc(link, code, "Desk")
        assert name and pc["link"] == link
        with pytest.raises(ValueError, match="no longer valid"):
            add_pc(link, code, "Desk")
        (row,) = store.devices()
        assert row["name"] == "Desk" and json.loads(row["grants"]) == WATCH

    cfg = {"pcs": {"Studio": pc}}
    switch = {}

    async def live(data, until):
        await until(lambda: data["pcs"].get("Studio", {}).get("state") == "Live")
        sample = data["pcs"]["Studio"]
        assert 0 < sample["ram"] <= 100 and sample["uptime"] > 0
        assert sample.keys() <= {"state", *READINGS}

    def turn(on):
        async def step(_data, _until):
            if on:
                switch["pc"] = other()
                await asyncio.to_thread(switch["pc"].__enter__)
            else:
                await asyncio.to_thread(switch["pc"].__exit__, None, None, None)

        return step

    async def leave(_data, _until):
        assert await asyncio.to_thread(pcs.leave_pc, pc) and not store.devices()

    async def remove(data, until):
        cfg["pcs"] = {}
        await until(lambda: data["pcs"] == {})

    watching(
        cfg,
        shows("Studio", "Offline"),
        turn(True),
        live,
        turn(False),
        shows("Studio", "Offline"),
        turn(True),
        live,
        leave,
        shows("Studio", "Renew"),
        remove,
        turn(False),
    )


def test_a_pc_can_do_nothing_but_watch(other):
    """What its saved session is worth to somebody who steals it."""
    store = other.store
    with other() as link:
        # The two kinds of codes cannot stand in for each other.
        digits = store.issue(GRANTS)
        with pytest.raises(ValueError, match="no longer valid"):
            add_pc(link, pc_code(digits, leaf(store.folder, OTHER)), "Desk")
        assert store.pending[0] == digits
        code = other.code()
        trusted = pcs.trusting(leaf(store.folder, OTHER))
        headers = {"Origin": link, "X-Halo": "dock"}
        with httpx.Client(verify=trusted, base_url=link, headers=headers) as http:
            body = {"code": read_code(code)[0], "name": "Phone"}
            assert http.post("/api/v1/pair", json=body).status_code == 401
            _, pc = add_pc(link, code, "Desk")
            http.cookies.set("__Host-halo", pc["token"])
            summary = http.get("/api/v1/summary").raise_for_status().json()
            assert sorted(summary) == sorted(READINGS) and summary["ram"] > 0
            for path in ("status", "metrics", "layouts", "files", "connection"):
                assert http.get("/api/v1/" + path).status_code == 403, path
            for path in ("layout", "standby", "display", "actions/lock", "clipboard"):
                assert http.post("/api/v1/" + path, json={}).status_code == 403, path
        with (
            pytest.raises(Exception, match="403"),
            connect(
                link.replace("https", "wss") + "/api/v1/live",
                ssl=trusted,
                proxy=None,
                origin=link,
                additional_headers={"Cookie": "__Host-halo=" + pc["token"]},
            ),
        ):
            pass
        (row,) = store.devices()
        with pytest.raises(ValueError, match="Unknown permission"):
            store.update_grants(row["id"], ["control"], row["grants"])
        # After too many attempts even the right code has to wait. It stays valid.
        code = other.code()
        for _ in range(6):
            with pytest.raises(ValueError):
                add_pc(link, "0000 0000" + code[9:], "Desk")
        with pytest.raises(ValueError, match="Wait a minute"):
            add_pc(link, code, "Desk")
        assert store.pending[0] == read_code(code)[0]


def test_a_phone_sees_the_other_pc_through_this_one(other, tmp_path):
    here = agent(tmp_path / "here", HERE)
    with other() as link, here() as shown:
        _, pc = add_pc(link, other.code(), "Desk")
        here.store.update_settings({"pcs": {"Studio": pc}})
        trusted = pcs.trusting(leaf(here.store.folder, HERE))
        for grants, sees in ((["integrations"], True), (["control"], False)):
            token = here.store.add("Phone", grants)
            with connect(
                shown.replace("https", "wss") + "/api/v1/live",
                ssl=trusted,
                proxy=None,
                origin=shown,
                additional_headers={"Cookie": "__Host-halo=" + token},
            ) as ws:
                for _ in range(6):
                    sample = json.loads(ws.recv(timeout=12))
                    state = sample.get("links", {}).get("pcs", {}).get("Studio", {})
                    if state.get("state") == "Live" or not sees:
                        break
                assert (state.get("ram", 0) > 0) == sees
                assert pc["token"] not in str(sample) and link not in str(sample)
    # A PC that watches is not a phone. It neither keeps the other one awake nor proves
    # that phones can reach it.
    assert other.live.phone_seen < 0 < here.live.phone_seen
    assert other.server.phones and not other.server.visits()


def test_a_stranger_gets_neither_code_nor_session(tmp_path):
    """Somebody on the same Wi-Fi answers for the other PC."""
    real = leaf(tmp_path / "real", OTHER)
    with impostor(tmp_path / "false", lambda _: (b'{"host":"x"}', {})) as (link, asked):
        with pytest.raises(ValueError, match="does not belong to the PC"):
            add_pc(link, pc_code("12345678", real), "Desk")
        cfg = {"pcs": {"Desk": entry(link, real)}}
        watching(cfg, shows("Desk", "Stranger"))
    assert asked == []
    # The right PC, but reached through another link than the one it shows.
    with impostor(tmp_path, lambda _: (b"{}", {}), HERE) as (link, asked):
        with pytest.raises(httpx.ConnectError) as refused:
            add_pc(link, pc_code("12345678", leaf(tmp_path, HERE)), "Desk")
        assert "shows a different link" in pc_editor.explain(refused.value, link)
    assert asked == []


def test_only_one_certificate_and_its_own_name_are_trusted(tmp_path):
    mine = leaf(tmp_path, OTHER)
    context = pcs.trusting(mine)
    assert (
        context.get_ca_certs(binary_form=True) == []
    )  # It is no authority for others.
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    with impostor(tmp_path, lambda _: (b"{}", {})) as (link, _):
        where = (OTHER, int(link.rpartition(":")[2]))
        for name, fits in (
            (OTHER, True),
            (HERE, False),
            ("halo-1234abcd.local", False),
        ):
            with socket.create_connection(where, 5) as raw:
                if fits:
                    context.wrap_socket(raw, server_hostname=name).close()
                else:
                    with pytest.raises(ssl.SSLCertVerificationError):
                        context.wrap_socket(raw, server_hostname=name)
    with pytest.raises(ValueError):
        pcs.trusting(b"")


def test_only_plain_numbers_come_through():
    raw = {
        "cpu": 12.5,
        "ram": "50",
        "gpu": True,
        "uptime": math.inf,
        "cpuTemp": math.nan,
        "gpuTemp": 10**400,
        "host": "<b>x</b>",
        "processes": [{"name": "private.exe"}],
    }
    assert pcs.readings(json.dumps(raw)) == {"cpu": 12.5}


def test_damaged_settings_and_answers_stay_with_their_own_pc(tmp_path):
    good = b'{"cpu":7}'
    odd = [
        (b"[" * 4000, {}),
        (b"no json", {}),
        (b"[]", {}),
        (b'{"cpu":8}' + b" " * 5000, {}),
        # Unpacking is refused, because 500 bytes can turn into gigabytes.
        (gzip.compress(b'{"cpu":9}'), {"Content-Encoding": "gzip"}),
        (good, {"Set-Cookie": "__Host-halo=stolen; Secure; Path=/"}),
    ]
    cookies = []

    def answer(request):
        cookies.append(request.headers["cookie"])
        return odd.pop(0) if odd else (good, {})

    with impostor(tmp_path, answer) as (link, _):
        fine = entry(link, leaf(tmp_path, OTHER))
        bad = {
            "Text": "x",
            "None": None,
            "Empty": {},
            "Cut": {**fine, "certificate": "eA=="},
        }

        async def separate(data, until):
            def looking():
                seen.append(data["pcs"].get("Good", {}).get("cpu"))
                return not odd and len(cookies) > 8

            seen = []
            await until(lambda: data["pcs"].get("Good") == {"state": "Offline"})
            await until(looking)
            await until(lambda: data["pcs"]["Good"] == {"state": "Live", "cpu": 7})
            assert set(seen) <= {None, 7}
            assert all(data["pcs"][name] == {"state": "Renew"} for name in bad)
            for name in bad:
                del cfg["pcs"][name]
            await until(lambda: list(data["pcs"]) == ["Good"])

        cfg = {"pcs": {**bad, "Good": fine}}
        watching(cfg, separate)
    # Another PC cannot change the session either.
    assert set(cookies) == {"__Host-halo=secret"}

    def generous(_request):
        cookies.append("")
        return good * 1000, {"Set-Cookie": f"extra{len(cookies)}=1; Secure; Path=/"}

    async def jar(link):
        async with pcs.connection(link, leaf(tmp_path, OTHER), "secret") as http:
            for _ in range(3):
                with pytest.raises(ValueError):
                    await pcs.ask(http, "GET", "/summary")
            return len(http.cookies)

    # Nor can it pile up cookies here with every answer.
    with impostor(tmp_path, generous) as (link, _):
        assert asyncio.run(jar(link)) == 1
    # Something that is not a list of PCs at all.
    for nothing in (None, [], "x"):

        async def empty(data, until):
            await until(lambda: data["pcs"] == {})

        watching({"pcs": nothing}, empty)


def test_a_name_that_nobody_answers_does_not_hold_up_a_restart(other, monkeypatch):
    """Windows searches 7 s for a PC that sleeps. This one must not wait for that."""
    lookup, searching, done = socket.getaddrinfo, threading.Event(), threading.Event()

    def slow(name, *args, **kwargs):
        if "halo-0000beef" not in str(name):
            return lookup(name, *args, **kwargs)
        searching.set()
        done.wait(8)
        raise socket.gaierror(11001, "getaddrinfo failed")

    monkeypatch.setattr(socket, "getaddrinfo", slow)
    asleep = entry("https://halo-0000beef.local:8765", leaf(other.store.folder, OTHER))
    other.store.update_settings({"pcs": {"Asleep": asleep}})
    try:
        with other():
            assert searching.wait(8)
        assert other.took < 5
    finally:
        done.set()


@pytest.fixture
def window(tmp_path, tk_app):
    store = Store(tmp_path / "here")
    store.update_settings({"name": "Desk"})
    live = SimpleNamespace(links=SimpleNamespace(data={}))
    app = SimpleNamespace(state=SimpleNamespace(live=live))
    server = SimpleNamespace(started=True, config=SimpleNamespace(app=app))
    panel = SimpleNamespace(root=tk_app, store=store, server=server, ca=None, url="")
    editor = PcEditor(panel, COLORS)
    editor.withdraw()

    def pump(check):
        end = time.monotonic() + 12
        while not check():
            assert time.monotonic() < end, editor.said()
            tk_app.update()
            time.sleep(0.01)

    def add(link, code):
        for field, text in ((editor.link, link), (editor.code, code)):
            field.delete(0, "end")
            field.insert(0, text)
        editor.add.invoke()
        pump(lambda: "Asking" not in editor.said())
        return editor.said()

    def rows():
        editor.refresh()
        return [editor.list.item(row, "values") for row in editor.list.get_children()]

    editor.said = lambda: editor.message.cget("text")
    editor.press, editor.rows, editor.pump, editor.store = add, rows, pump, store
    editor.states = live.links.data
    yield editor
    editor.destroy()


def test_the_window_adds_renews_and_removes_a_pc(other, window):
    store = window.store
    # The router gave the other PC an address that this one had before.
    certificates(store.folder, OTHER)
    assert "Enter the link" in window.press("example.com", "")
    assert "whole code" in window.press(OTHER, "4821 7730")
    with other() as link:
        assert "does not belong" in window.press(link, pc_code("12345678", b"x"))
        assert "Nothing answers" in window.press(f"{OTHER}:1", other.code())
        assert "is added" in window.press(link, other.code())
        (name,) = store.cfg["pcs"]
        assert window.rows() == [(name, "Waiting")]
        assert not window.link.get() and not window.code.get()
        first = store.cfg["pcs"][name]
        # Later the session has ended. A click brings back the link.
        window.states["pcs"] = {name: {"state": "Renew"}}
        assert window.rows() == [(name, "Add it again")]
        window.list.selection_set(window.list.get_children()[0])
        window.list.event_generate("<ButtonRelease-1>")
        assert window.link.get() == link
        # A hidden window gets no keys, so only check that the arrow keys do the same.
        assert "fill" in window.list.bind("<KeyRelease-Down>")
        assert "is added" in window.press(link, other.code())
        assert list(store.cfg["pcs"]) == [name]
        assert store.cfg["pcs"][name]["token"] != first["token"]
        # The old session does not stay behind on the other PC.
        window.pump(lambda: len(other.store.devices()) == 1)
        # Another PC has this address now. It takes the place, but not the name.
        moved = {"Old box": store.cfg["pcs"][name], "Last": {"link": "x"}}
        store.update_settings({"pcs": moved})
        window.press(link, other.code())
        assert list(store.cfg["pcs"]) == [name, "Last"]
        window.pump(lambda: len(other.store.devices()) == 1)
        # Two different PCs can have the same name.
        store.update_settings({"pcs": {name: {**first, "link": "x"}}})
        window.press(link, other.code())
        assert list(store.cfg["pcs"]) == [name, f"{name} 2"]
        window.rows()
        window.list.selection_set([])
        window.remove()
        assert "Select a PC" in window.said()
        window.list.selection_set(window.list.get_children()[1])
        window.remove()
        window.pump(lambda: len(other.store.devices()) == 1)
        assert list(Store(store.folder).cfg["pcs"]) == [name]
    # The other PC is off by now, so its device list has to be cleaned up there.
    store.update_settings({"pcs": {name: first}})
    window.rows()
    window.list.selection_set(window.list.get_children()[0])
    window.remove()
    window.pump(lambda: "did not answer" in window.said())
    assert not store.cfg["pcs"] and window.rows() == []


def test_closing_the_window_loses_no_answer(other, window, monkeypatch):
    store, root = window.store, window.panel.root
    errors, answer = [], threading.Event()
    root.tk.createcommand("bgerror", lambda *text: errors.append(text))
    monkeypatch.setattr(root, "report_callback_exception", lambda *e: errors.append(e))
    monkeypatch.setattr(pc_editor, "leave_pc", lambda _pc: answer.wait(8))
    store.update_settings({"pcs": {"One": {"link": "1"}, "Two": {"link": "2"}}})
    try:
        with other() as link:
            for _ in range(2):
                window.rows()
                window.list.selection_set(window.list.get_children()[0])
                window.remove()
            window.link.insert(0, link)
            window.code.insert(0, other.code())
            window.add.invoke()
            window.destroy()
            answer.set()
            # The code works only once, so the other PC must not wait for this one in vain.
            window.pump(lambda: store.cfg["pcs"])
            window.pump(lambda: root.tk.call("after", "info") == "")
        assert len(other.store.devices()) == 1 and not errors
    finally:
        answer.set()
        root.tk.deletecommand("bgerror")


def test_the_window_explains_what_to_do(window, monkeypatch, caplog):
    caplog.set_level("INFO", "agent.connection")
    link, names = "https://halo-0000beef.local:8765", []
    # The name of this PC in config.json can be blank or typed without quotes.
    for name, problem, advice in (
        ("Desk", socket.gaierror(11001, "not found"), "clear Stable phone link"),
        (7, httpx.ConnectError("certificate has expired"), "Restart H.A.L.O."),
        ("  ", TimeoutError("too slow"), "Nothing answers at " + link),
        (None, ValueError("Said by the check"), "Said by the check"),
    ):

        def fail(_link, _code, name, problem=problem):
            names.append(name)
            raise problem

        window.store.update_settings({"name": name})
        monkeypatch.setattr(pc_editor, "add_pc", fail)
        assert advice in window.press(link, "x")
    assert names == ["Desk", "7"] + [socket.gethostname()[:40]] * 2
    # One sentence stands for many reasons, so the exact one is in the log.
    for reason in ("not found", "has expired", "too slow", "Said by the check"):
        assert reason in caplog.text
    # This PC does not watch itself.
    window.panel.url = pc_link(OTHER)
    assert "link of this PC" in window.press(OTHER, "x")


def test_a_pc_that_cannot_be_saved_leaves_no_session_behind(
    other, window, monkeypatch, caplog
):
    caplog.set_level("INFO", "agent.connection")

    def locked(_changes):
        raise PermissionError("config.json is open in another program")

    monkeypatch.setattr(window.store, "update_settings", locked)
    with other() as link:
        assert "Could not save" in window.press(link, other.code())
        assert "open in another program" in caplog.text
        assert not other.store.pending
        window.pump(lambda: not other.store.devices())


def test_the_window_makes_a_code_for_the_other_pc(other, window):
    panel, store = window.panel, window.store
    window.invite()
    assert "press Connect" in window.expiry.cget("text") and not store.pending
    panel.store = other.store
    with other() as panel.url:
        panel.ca = other.ca
        window.invite()
        link, code = window.invitation.cget("text").splitlines()
        assert link == panel.url and "remaining" in window.expiry.cget("text")
        # The main window points here, also when this window was closed in the meantime.
        again = PcEditor(panel, COLORS)
        again.withdraw()
        assert again.invitation.cget("text") == f"{link}\n{code}"
        again.destroy()
        assert add_pc(link, code, "Desk")
        window.rows()
        assert not window.invitation.cget("text")
        assert "was used" in window.expiry.cget("text")
        # A code for a phone takes its place in the main window.
        window.invite()
        other.store.issue(["control"])
        window.rows()
        assert not window.invitation.cget("text")
