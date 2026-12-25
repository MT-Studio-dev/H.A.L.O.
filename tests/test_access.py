"""List what every endpoint requires, so a new one cannot be added without a decision."""

import pytest
from fastapi.testclient import TestClient

from agent import windows
from agent.server import API, CONTROL, LINKS, POWER, make_app
from agent.store import GRANTS, WATCH, Store

URL = "http://127.0.0.1:8765"
HEADERS = {"origin": URL, "x-halo": "dock"}
# WATCHING also admits another PC, which may do nothing else.
OPEN, WATCHING, PAIRED = "open", "watching", "paired"
ACCESS = {
    ("POST", "/pair"): OPEN,  # Needs the one-time code instead.
    ("GET", "/summary"): WATCHING,
    ("POST", "/forget"): WATCHING,
    ("GET", "/status"): PAIRED,
    ("GET", "/connection"): PAIRED,
    ("POST", "/weather/places"): "integrations",
    ("POST", "/weather/forecast"): "integrations",
    ("POST", "/display"): PAIRED,
    ("POST", "/standby"): PAIRED,
    ("POST", "/layout"): PAIRED,
    ("GET", "/layouts"): PAIRED,  # Without the names of apps for a monitor.
    ("GET", "/metrics"): PAIRED,
    ("WS", "/live"): PAIRED,
    ("POST", "/prepare/{key}"): "power",
    ("POST", "/actions/{key}"): PAIRED,  # Each action has its own permission below.
    ("POST", "/clipboard"): "share",
    ("POST", "/capture"): "share",
    ("POST", "/upload"): "share",
    ("GET", "/files"): "share",
    ("GET", "/download"): "share",
}


@pytest.fixture
def dock(tmp_path, monkeypatch):
    """Fail the test if a refused request ever reaches a Windows action."""

    async def nothing():
        return {}

    def reached(*_args, **_kwargs):
        raise AssertionError("A refused request reached Windows")

    monkeypatch.setattr(windows, "audio", dict)
    monkeypatch.setattr(windows, "outputs", dict)
    monkeypatch.setattr(windows, "now_playing", nothing)
    for name in ("capture", "clip"):
        monkeypatch.setattr(windows, name, reached)
    store = Store(tmp_path)
    app = make_app(store, URL)
    with TestClient(app, base_url=URL, headers=HEADERS) as client:
        yield store, app, client


def pair(store, client, grants):
    client.cookies.clear()
    body = {"code": store.issue(grants), "name": "Test"}
    assert client.post(API + "/pair", json=body).status_code == 200


def endpoints(app):
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith(API):
            for method in getattr(route, "methods", None) or {"WS"}:
                if method != "HEAD":
                    yield method, path.removeprefix(API)


def test_every_endpoint_has_a_reviewed_requirement(dock):
    assert sorted(endpoints(dock[1])) == sorted(ACCESS)


def test_unpaired_devices_get_nothing(dock):
    _, _, client = dock
    for (method, path), needed in ACCESS.items():
        if needed == OPEN or method == "WS":
            continue
        url = API + path.format(key="sleep")
        assert client.request(method, url, json={}).status_code == 401, path
    with pytest.raises(Exception), client.websocket_connect(API + "/live") as stream:  # noqa: B017
        stream.receive_json()


def test_each_permission_is_required_and_none_implies_another(dock):
    store, _, client = dock
    for needed in GRANTS:
        pair(store, client, [grant for grant in GRANTS if grant != needed])
        for (method, path), listed in ACCESS.items():
            if listed == needed:
                url = API + path.format(key="sleep")
                response = client.request(method, url, json={})
                assert response.status_code == 403, path
                assert "not granted" in response.text, path


def test_endpoints_listed_as_paired_need_no_extra_permission(dock):
    """Otherwise the list above would hide a permission that users should know about."""
    store, _, client = dock
    pair(store, client, [])
    # Unpairing comes last, because it ends the session.
    for (method, path), listed in sorted(
        ACCESS.items(), key=lambda item: item[0][1] == "/forget"
    ):
        if listed not in (WATCHING, PAIRED) or method == "WS":
            continue
        if path != "/actions/{key}":
            response = client.request(method, API + path, json={})
            assert response.status_code != 401, path
            assert "not granted" not in response.text, path


def test_another_pc_reaches_only_the_summary(dock):
    store, _, client = dock
    client.cookies.set("halo_local", store.add("Desk", WATCH))
    for (method, path), listed in sorted(
        ACCESS.items(), key=lambda item: item[0][1] == "/forget"
    ):
        if listed != OPEN and method != "WS":
            url = API + path.format(key="sleep")
            refused = client.request(method, url, json={}).status_code == 403
            assert refused == (listed != WATCHING), path


def test_actions_need_their_own_permission(dock):
    store, _, client = dock
    groups = {"control": CONTROL, "power": POWER, "integrations": LINKS}
    for needed, keys in groups.items():
        pair(store, client, [grant for grant in GRANTS if grant != needed])
        for key in keys:
            response = client.post(API + "/actions/" + key, json={})
            assert response.status_code == 403, key
            assert "not granted" in response.text, key
