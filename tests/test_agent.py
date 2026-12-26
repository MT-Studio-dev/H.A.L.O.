import asyncio
import ctypes
import json
import os
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from agent import windows
from agent.host import certificates
from agent.sensors import hardware
from agent.server import API, make_app
from agent.store import GRANTS, Store
from agent.telemetry import Monitor

URL = "https://127.0.0.1:8766"
WS_URL = "wss://127.0.0.1:8766/api/v1/live"
HEADERS = {"origin": URL, "x-halo": "dock"}


@pytest.fixture
def dock(tmp_path, monkeypatch):
    store = Store(tmp_path)
    app = make_app(store, URL)
    fake = Mock()
    monkeypatch.setattr(windows, "command", fake)
    monkeypatch.setattr(windows, "audio", lambda: {"volume": 32})
    monkeypatch.setattr(windows, "outputs", dict)
    monkeypatch.setattr(windows, "now_playing", async_empty)
    with TestClient(app, base_url=URL, headers=HEADERS) as client:
        for _ in range(80):
            if app.state.live.stamp:
                break
            time.sleep(0.05)
        assert app.state.live.stamp
        yield store, client, fake


async def async_empty():
    return None


def pair(store, client, grants=GRANTS):
    code = store.issue(grants)
    data = {"name": "Test", "code": code}
    r = client.post(API + "/pair", json=data)
    assert r.status_code == 200, r.text
    assert "HttpOnly" in r.headers["set-cookie"]
    assert "Secure" in r.headers["set-cookie"]
    assert client.post(API + "/pair", json=data).status_code == 401


def test_live_service_changes_stay_private_and_telemetry_continues(dock):
    store, client, fake = dock
    pair(store, client, ["integrations"])

    class LocalHealth(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204 if self.path == "/private-check" else 503)
            self.end_headers()

        def log_message(self, *args):
            return

    with HTTPServer(("127.0.0.1", 0), LocalHealth) as http:
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{http.server_port}"
            with client.websocket_connect(WS_URL) as ws:
                initial = ws.receive_json()
                store.set_workspace(
                    {"App": url + "/private-check", "Offline": url + "/error"}, ""
                )
                for _ in range(4):
                    sample = ws.receive_json()
                    checks = sample["links"]["services"]
                    if len(checks) == 2:
                        break
                assert sample["time"] > initial["time"]
                assert checks["App"]["code"] == 204 and checks["Offline"]["code"] == 503
                assert "private-check" not in str(sample)
                assert url not in str(sample)
                store.set_workspace({}, "")
                for _ in range(4):
                    after = ws.receive_json()
                    if not after["links"]["services"]:
                        break
                assert after["time"] > sample["time"] and not after["links"]["services"]
                row = store.devices()[0]
                assert store.update_grants(row["id"], [], row["grants"])
                assert "links" not in client.get(API + "/metrics").json()
                assert not fake.called
        finally:
            http.shutdown()
            worker.join(3)


def test_connection_check_requires_active_pairing(dock):
    store, client, fake = dock
    assert client.get(API + "/connection").status_code == 401
    pair(store, client, [])
    device = client.get(API + "/status").json()["device"]
    assert device["expires"] > time.time() * 1000
    assert "token" not in device
    detail = client.get(API + "/connection").json()
    assert detail["secure"] and 0 <= detail["sampleAgeMs"] < 6000
    assert len(detail) == 3
    store.revoke(device["id"])
    assert client.get(API + "/connection").status_code == 401
    assert not fake.called


def test_weather_and_display_permissions(dock, monkeypatch):
    from agent import weather
    from tests.test_weather import forecast_sample

    monkeypatch.setattr(weather, "fetch", forecast_sample)
    store, client, _ = dock
    coords = {"lat": 12.97, "lon": 77.59}
    screen = {"width": 412, "height": 836, "fits": True, "weather": True}
    assert client.post(API + "/display", json=screen).status_code == 401
    pair(store, client, [])
    assert client.post(API + "/weather/forecast", json=coords).status_code == 403
    assert (
        client.post(API + "/weather/places", json={"name": "Mumbai"}).status_code == 403
    )
    pair(store, client, ["integrations"])
    assert client.post(API + "/display", json=screen).is_success
    assert client.post(API + "/display", json=dict(screen, width=-1)).status_code == 422
    assert (
        client.post(API + "/weather/forecast", json=dict(coords, lat=91)).status_code
        == 422
    )
    assert (
        client.post(
            API + "/weather/forecast", json=dict(coords, url="anything")
        ).status_code
        == 422
    )
    assert len(client.post(API + "/weather/forecast", json=coords).json()["daily"]) == 5


def test_boundary(dock):
    store, client, fake = dock
    assert client.get(API + "/metrics").status_code == 401
    assert client.post(API + "/actions/lock", json={}).status_code == 401
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(WS_URL):
        pass
    pair(store, client)
    for headers in [
        {"origin": "https://other.invalid"},
        {"host": "other.invalid"},
        {"x-halo": ""},
    ]:
        assert (
            client.post(API + "/actions/lock", json={}, headers=headers).status_code
            == 403
        )
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(WS_URL, headers={"origin": "https://other.invalid"}),
    ):
        pass
    assert not fake.called


def test_live_revoke(dock):
    store, client, fake = dock
    pair(store, client, [])
    assert client.get(API + "/metrics").json()["history"]
    with client.websocket_connect(WS_URL) as stream:
        assert "cpu" in stream.receive_json()
        assert client.post(API + "/actions/lock", json={}).status_code == 403
        assert client.post(API + "/capture", json={}).status_code == 403
        assert client.get(API + "/files").status_code == 403
        store.revoke(store.devices()[0]["id"])
        with pytest.raises(WebSocketDisconnect):
            for _ in range(3):  # A reading from before may still arrive.
                stream.receive_json()
    assert client.get(API + "/status").status_code == 401
    assert not fake.called


def reading(stream, grants):
    """The next reading with these permissions. One from before may still arrive."""
    for _ in range(3):
        packet = stream.receive_json()
        if packet["grants"] == grants:
            return packet
    pytest.fail(f"No reading with {grants}")


def test_edit_grants_updates_live_pairing_without_changing_cookie(dock):
    store, client, fake = dock
    pair(store, client, ["control", "power"])
    before = client.get(API + "/status").json()["device"]
    cookie = client.cookies["__Host-halo"]
    other = store.add("Other", ["share"])
    nonce = client.post(API + "/prepare/restart", json={}).json()["nonce"]
    with client.websocket_connect(WS_URL) as stream:
        assert stream.receive_json()["grants"] == ["control", "power"]
        row = next(d for d in store.devices() if d["id"] == before["id"])
        assert store.update_grants(row["id"], ["integrations"], row["grants"])
        assert not store.update_grants(row["id"], ["share"], row["grants"])
        with pytest.raises(ValueError):
            store.update_grants(row["id"], ["unknown"], row["grants"])
        assert (
            client.post(API + "/actions/volume", json={"value": 20}).status_code == 403
        )
        assert client.post(API + "/prepare/restart", json={}).status_code == 403
        assert client.get(API + "/files").status_code == 403
        assert "links" in reading(stream, ["integrations"])
        current = client.get(API + "/status").json()
        assert not current["apps"] and current["device"]["grants"] == ["integrations"]
        row = next(d for d in store.devices() if d["id"] == before["id"])
        assert store.update_grants(row["id"], ["power", "share"], row["grants"])
        assert client.get(API + "/files").is_success
        assert (
            client.post(API + "/actions/restart", json={"confirm": nonce}).status_code
            == 409
        )
        assert not fake.called
        assert "links" not in reading(stream, ["power", "share"])
    after = client.get(API + "/status").json()["device"]
    assert client.cookies["__Host-halo"] == cookie
    assert (before["id"], before["expires"]) == (after["id"], after["expires"])
    assert store.device(other)["grants"] == ["share"]
    assert Store(store.folder).device(cookie)["grants"] == ["power", "share"]
    store.revoke(after["id"])
    assert not store.update_grants(after["id"], [], row["grants"])


def test_actions(dock):
    store, client, fake = dock
    pair(store, client)
    for k, v in [
        ("shell", "dir"),
        ("volume", -1),
        ("volume", True),
        ("launch", "bad.exe"),
        ("mute", 0),
        ("sleep", None),
    ]:
        assert client.post(API + "/actions/" + k, json={"value": v}).status_code >= 400
    assert not fake.called
    assert client.post(API + "/actions/volume", json={"value": 45}).is_success
    assert fake.call_args.args[:2] == ("volume", 45)
    nonce = client.post(API + "/prepare/shutdown", json={}).json()["nonce"]
    for expected in (200, 409):
        assert (
            client.post(API + "/actions/shutdown", json={"confirm": nonce}).status_code
            == expected
        )
    assert fake.call_count == 2
    client.app.state.live.stamp = 0
    assert client.post(API + "/actions/lock", json={}).status_code == 503
    assert fake.call_count == 2


def test_a_started_program_leaves_our_files_alone(tmp_path, monkeypatch):
    kernel, own, normal = ctypes.windll.kernel32, str(tmp_path), dict(os.environ)

    def folder():
        text = ctypes.create_unicode_buffer(300)
        kernel.GetDllDirectoryW(300, text)
        return text.value

    started = []
    monkeypatch.setattr(
        windows.subprocess,
        "Popen",
        lambda _words, env, **_: started.append((folder(), env)),
    )
    # What PyInstaller changes when HALO.exe starts.
    monkeypatch.setattr(sys, "_MEIPASS", own, raising=False)
    monkeypatch.setenv("TCL_LIBRARY", own + r"\_tcl_data")
    monkeypatch.setenv("PATH", own + r"\pywin32_system32", prepend=os.pathsep)
    kernel.SetDllDirectoryW(own)
    try:
        windows.command("launch", "Editor", {"Editor": tmp_path / "editor.exe"})
        assert started == [("", normal)] and folder() == own
    finally:
        kernel.SetDllDirectoryW(None)


def test_windows_is_asked_once_for_the_media_manager(monkeypatch):
    asked = []

    async def request():
        asked.append(Mock())
        return asked[-1]

    def session():
        return asyncio.run(windows.media_session())

    monkeypatch.setattr(windows, "Media", Mock(request_async=request))
    monkeypatch.setattr(windows, "media_manager", None)
    session(), session()
    assert len(asked) == 1
    asked[0].get_current_session.side_effect = OSError
    with pytest.raises(OSError):
        session()
    assert session() is asked[1].get_current_session()


def test_files(dock):
    store, client, _ = dock
    pair(store, client)
    for name in ("../config.json", "NUL.txt", "a.exe", "a:ads.txt", "x\\evil.txt"):
        assert (
            client.post(
                API + "/upload", content=b"no", headers={"x-name": name}
            ).status_code
            == 400
        )
    assert client.post(
        API + "/upload", content=b"hi", headers={"x-name": "demo.txt"}
    ).is_success
    assert (store.folder / "Inbox/demo.txt").read_bytes() == b"hi"
    assert (
        client.post(
            API + "/upload", content=b"no", headers={"x-name": "demo.txt"}
        ).status_code
        == 409
    )
    assert (
        client.get(API + "/download", params={"name": "../config.json"}).status_code
        == 400
    )
    (store.folder / "Outbox/demo.txt").write_bytes(b"OK")
    assert client.get(API + "/download", params={"name": "demo.txt"}).content == b"OK"


def test_the_longest_clipboard_text_fits_in_every_script(dock, monkeypatch):
    store, client, _ = dock
    pair(store, client, ["share"])
    monkeypatch.setattr(windows, "clip", lambda text: text)
    text = "\u0928" * 20000
    body = json.dumps({"value": text}, ensure_ascii=False).encode()
    headers = {"content-type": "application/json"}
    reply = client.post(API + "/clipboard", content=body, headers=headers)
    assert reply.status_code == 200 and reply.json()["text"] == text


def test_pairing_codes_cannot_be_guessed(dock):
    """Eight digits are only safe because nobody gets enough attempts."""
    store, client, _ = dock
    code = store.issue([])
    wrong = f"{(int(code) + 1) % 100_000_000:08}"

    def attempt(visitor, digits):
        body = {"name": "Stranger", "code": digits}
        return visitor.post(API + "/pair", json=body).status_code

    assert [attempt(client, wrong) for _ in range(6)] == [401] * 6
    # From now on, not even the right code gets in.
    assert attempt(client, code) == 429
    # More addresses do not help for long either.
    results = []
    for number in range(2, 12):
        address = (f"192.168.1.{number}", 50000)
        other = TestClient(client.app, base_url=URL, headers=HEADERS, client=address)
        results += [attempt(other, wrong) for _ in range(6)]
    assert results.count(401) == 24 and set(results[24:]) == {429}
    assert not store.devices()


def test_a_look_outlives_its_pairing_and_hides_apps_from_monitors(dock):
    store, client, _ = dock
    assert client.get(API + "/layouts").status_code == 401
    assert client.post(API + "/layout", json={}).status_code == 401
    pair(store, client)
    steps = [{"key": "launch", "value": "Notepad"}]
    look = {
        "theme": "Ember",
        "night": "Orbit",
        "automatic": False,
        "from": "21:00",
        "to": "07:00",
        "accent": "",
        "layouts": {"OverviewPortrait": [{"id": "cpu", "wide": True}]},
        "hour24": True,
        "awake": False,
        "idle": 0,
        "shift": True,
        "motion": False,
        "refresh": 2,
        "alert": 85,
        "showWeather": True,
        "fahrenheit": False,
        "macros": [{"name": "Work", "steps": steps, "profile": "Focus"}],
        "shortcuts": ["Notepad"],
    }
    plain = {k: v for k, v in look.items() if k not in ("macros", "shortcuts")}

    def save(**changes):
        return client.post(API + "/layout", json={**look, **changes}).status_code

    assert save(theme="Orbit") == save() == 200
    (own,) = client.get(API + "/layouts").json()
    assert own["own"] and own["name"] == "Test" and own["look"] == look
    assert abs(own["saved"] - time.time() * 1000) < 5000
    # A phone may still show the page of an older version, which knows no animations. Copying its
    # layout must not switch them on or off elsewhere.
    older = {k: v for k, v in look.items() if k != "motion"}
    assert client.post(API + "/layout", json=older).status_code == 200
    assert client.get(API + "/layouts").json()[0]["look"] == older
    assert save() == 200
    (own,) = client.get(API + "/layouts").json()
    # Nothing that could break the list for the other displays gets into it.
    deep = json.loads("[" * 900 + "]" * 900)
    for bad in (
        {"theme": deep},
        {"layouts": {"x": deep}},
        {"place": "here"},
        {"macros": [{**look["macros"][0], "steps": [{"key": "lock", "value": 1}]}]},
        {"shortcuts": ["x" * 20000]},
    ):
        assert save(**bad) in (413, 422), bad
    # Refusing costs time that other phones need, so keep it short and count it as well.
    headers = {"content-type": "application/json"}
    for body in (
        '{"theme":' + "[" * 9000 + "]" * 9000 + "}",
        json.dumps({"macros": [{}] * 4000}),
        "",
    ):
        refused = client.post(API + "/layout", content=body, headers=headers)
        assert refused.status_code == 422 and len(refused.content) < 100
    assert client.post(API + "/display", json={"x": "y" * 20000}).status_code == 413
    assert client.get(API + "/layouts").json() == [own]
    assert {save(place="here") for _ in range(25)} == {422, 429}
    # The same phone pairs again, for example under the other link.
    store.revoke(store.devices()[0]["id"])
    pair(store, client, [])
    (old,) = client.get(API + "/layouts").json()
    assert not old["own"] and old["look"] == plain
    # A display with few rights cannot slip a macro to one that has more, nor empty its list.
    assert save(theme="Pulse") == 200
    phone = {"id": "phone", "grants": list(GRANTS)}
    assert store.looks(phone)[0]["look"] == {**plain, "theme": "Pulse"}
    # Old looks make room for new ones.
    for number in range(15):
        store.save_look({"id": str(number), "name": f"Phone {number}"}, "{}")
    names = [row["name"] for row in client.get(API + "/layouts").json()]
    assert names == [f"Phone {number}" for number in range(14, 2, -1)]


@pytest.mark.parametrize("path", ["/layout", "/upload"])
def test_a_phone_that_leaves_while_it_sends_is_no_error(dock, path):
    store, client, _ = dock
    pair(store, client)
    headers = {
        **HEADERS,
        "host": "127.0.0.1:8766",
        "content-type": "application/json",
        "content-length": "500",
        "x-name": "clip.mp4",
        "cookie": "; ".join(f"{k}={v}" for k, v in client.cookies.items()),
    }
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": API + path,
        "query_string": b"",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
        "client": ("192.168.1.30", 50000),
        "server": ("127.0.0.1", 8766),
    }
    answers = []

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        answers.append(message)

    client.portal.call(client.app, scope, receive, send)
    assert answers[0]["status"] == 400


def test_a_phone_in_standby_lets_the_pc_sleep(dock):
    store, client, _ = dock
    pair(store, client, [])
    live = client.app.state.live

    def seen():
        live.phone_seen = 0.0
        end = time.monotonic() + 3
        while not live.phone_seen and time.monotonic() < end:
            time.sleep(0.02)
        return live.phone_seen > 0

    with client.websocket_connect(WS_URL):
        assert seen()
        for resting in (True, False):
            body = {"standby": resting}
            assert client.post(API + "/standby", json=body).status_code == 200
            assert seen() == (not resting)


def test_expiry_rate_and_sensors(tmp_path, monkeypatch):
    store = Store(tmp_path)
    code = store.issue([])
    with monkeypatch.context() as m:
        m.setattr(time, "monotonic", lambda: store.pending[1] + 2)
        assert store.redeem(code, "Expired") is None
    assert store.rate("test", 1, 60) and not store.rate("test", 1, 60)
    assert (
        hardware(
            {
                "Text": "Temperatures",
                "Children": [{"Text": "CPU Package", "Value": "51.0 °C"}],
            }
        )["cpuTemp"]
        == 51
    )
    sample = Monitor(store.cfg).sample()
    assert 0 <= sample["cpu"] <= 100 and sample["drives"]
    ca, crt, key = certificates(tmp_path, "192.168.1.9")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    assert ca.is_file() and "PRIVATE" not in crt.read_text()


def test_connected_devices_never_expose_config_and_stop_on_revocation(dock):
    from agent.devices import Broker, Home

    store, client, fake = dock
    pair(store, client, ["integrations"])
    links = client.app.state.live.links
    broker = Broker(
        {
            "host": "hidden.test",
            "password": "hidden-pass",
            "sensors": {"Studio": "hidden/status"},
            "actions": {"Lamp": {"topic": "hidden/set", "payload": "hidden-on"}},
        }
    )
    links.mqtt = broker
    broker.state("Connected")
    broker.receive("hidden/status", b"28")
    links.home = Home(
        {
            "url": "http://hidden.test",
            "token": "hidden-token",
            "entities": {"Fan": "fan.hidden", "Meter": "sensor.hidden"},
        }
    )
    links.data["agenda"] = {"events": [{"title": "Busy"}]}
    status = client.get(API + "/status").json()
    data = client.get(API + "/metrics").json()
    assert status["home"] == ["Fan"] and status["mqtt"] == ["Lamp"]
    assert data["links"]["sensors"]["Studio"]["value"] == "28"
    assert "hidden" not in str(status) + str(data)
    for kind, command in (
        ("mqtt", "hidden/set"),
        ("home", "Meter"),
        ("home", "Fan"),
        ("mqtt", "Lamp"),
    ):
        response = client.post(API + "/actions/" + kind, json={"value": command})
        assert response.status_code == 409 and "hidden" not in response.text
    row = store.devices()[0]
    assert store.update_grants(row["id"], [], row["grants"])
    status = client.get(API + "/status").json()
    assert status["home"] == [] and status["mqtt"] == []
    assert "links" not in client.get(API + "/metrics").json()
    assert client.post(API + "/actions/mqtt", json={"value": "Lamp"}).status_code == 403
    assert not fake.called


def test_a_phone_learns_whether_this_pc_knows_a_frame_rate(dock):
    store, client, _ = dock
    pair(store, client)

    def known():
        return client.get(API + "/status").json()["fps"]

    client.app.state.live.frameview.available = False
    assert known() is False
    store.cfg["fps_file"] = "hidden.csv"
    assert known() is True
    store.cfg["fps_file"] = ""
    client.app.state.live.frameview.available = True
    assert known() is True


@pytest.mark.parametrize("text", ["", '{"name": "Desk",', "[]", "null", "\0" * 40])
def test_damaged_settings_name_their_file_and_stay_untouched(tmp_path, text):
    file = tmp_path / "config.json"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError) as problem:
        Store(tmp_path)
    assert str(file) in str(problem.value) and "damaged" in str(problem.value)
    assert file.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("config", [{}, {"name": None, "apps": None, "wake": None}])
def test_optional_config_keys_can_be_missing_or_null(tmp_path, monkeypatch, config):
    (tmp_path / "config.json").write_text(json.dumps(config))
    monkeypatch.setattr(windows, "audio", dict)
    monkeypatch.setattr(windows, "outputs", dict)
    monkeypatch.setattr(windows, "now_playing", async_empty)
    store = Store(tmp_path)
    app = make_app(store, URL)
    assert app.state.live.monitor.host
    with TestClient(app, base_url=URL, headers=HEADERS) as client:
        pair(store, client)
        assert client.get(API + "/status").json()["wake"] == []


def test_failed_screenshot_is_explained_and_logged(dock, monkeypatch):
    store, client, _ = dock

    def locked():
        raise OSError("screen grab failed")

    monkeypatch.setattr(windows, "capture", locked)
    pair(store, client)
    r = client.post(API + "/capture", json={})
    assert r.status_code == 409
    assert "Unlock the PC" in r.json()["detail"] and "grab" not in r.text
    assert store.sql("SELECT action, result FROM audit") == [
        {"action": "screenshot", "result": "unavailable"}
    ]
