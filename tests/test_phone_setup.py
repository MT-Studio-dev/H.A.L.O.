import socket
import ssl
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import phone_setup
from agent.discovery import phone_name
from agent.host import LOCAL, certificates, create_server, remember_connection
from agent.phone_setup import CertificateDownload, saved_serve, serve_origin
from agent.server import API
from agent.store import Store


@pytest.mark.parametrize("previous_trust", [True, False])
def test_temporary_qr_serves_only_public_der(tmp_path, previous_trust):
    ca = certificates(tmp_path, phone_name(tmp_path))[0]
    ip = "127.0.0.1"
    old = certificates(tmp_path, ip)[0] if previous_trust else None
    download = CertificateDownload(ip, ca, old.parent if old else None)
    try:
        for _ in range(150):
            if download.server.started:
                break
            time.sleep(0.04)
        assert download.server.started
        tls = ssl.create_default_context(cadata=old.read_bytes()) if old else True
        with httpx.Client(verify=tls, trust_env=False) as http:
            url = download.url
            assert url.startswith("https://" if old else "http://")
            assert http.head(url).is_success
            result = http.get(url)
            assert result.content == ca.read_bytes()
            assert result.headers["content-type"] == "application/x-x509-ca-cert"
            assert result.headers["cache-control"] == "no-store"
            assert http.post(url).status_code == 404
            assert (
                http.get(url, headers={"Host": "unrelated.example"}).status_code == 404
            )
            for path in ["/", "/private.key", API + "/status", "/HALO-Root.cer"]:
                assert (
                    http.get(url.removesuffix(download.path) + path).status_code == 404
                )
            download.expires = time.monotonic() - 1
            assert http.get(url).status_code == 404
    finally:
        download.close()
    assert not download.worker.is_alive()


@pytest.mark.parametrize(
    "bad",
    [
        "http://pc.demo.ts.net",
        "https://pc.demo.ts.net:80",
        "https://pc.demo.ts.net.bad",
        "https://pc.demo.ts.net/path",
        "https://user:pass@pc.demo.ts.net",
        "https://pc.demo.ts.net?x",
        "https://*",
    ],
)
def test_managed_origin_is_restricted(bad):
    with pytest.raises(ValueError):
        serve_origin(bad)


def test_managed_link_is_loopback_only_and_preserves_secure_pairing(tmp_path):
    store = Store(tmp_path)
    origin = "https://pc.example.ts.net:8765"
    remember_connection(tmp_path, LOCAL, "127.0.0.1", serve=origin)
    assert saved_serve(tmp_path) == origin
    server, url, ca = create_server(store, "127.0.0.1", serve=origin + "/")
    assert server.config.host == "127.0.0.1" and not ca and url == origin
    assert not (tmp_path / "tls").exists()
    with TestClient(
        server.config.app, base_url=origin, headers={"origin": origin, "x-halo": "dock"}
    ) as client:
        res = client.post(API + "/pair", json={"code": store.issue([]), "name": "Test"})
        assert res.is_success and "__Host-halo" in res.headers["set-cookie"]
        assert "Secure" in res.headers["set-cookie"]
        assert client.get(API + "/connection").json()["secure"]
        assert (
            client.get(API + "/status", headers={"host": "other.ts.net"}).status_code
            == 403
        )
        with client.websocket_connect(
            origin.replace("https://", "wss://") + API + "/live"
        ) as stream:
            assert stream.receive_json()["grants"] == []
    remember_connection(tmp_path, LOCAL, "127.0.0.1")
    assert saved_serve(tmp_path) is None


def test_iphone_browsers_that_cannot_install_it_are_sent_to_safari(tmp_path):
    name = phone_name(tmp_path)
    ca = certificates(tmp_path, name)[0]
    download = CertificateDownload("127.0.0.1", ca)
    iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    try:
        for _ in range(150):
            if download.server.started:
                break
            time.sleep(0.04)
        # Android names the file, but never the certificate, before installing it.
        assert download.url.endswith(f"/HALO-{name}.cer")
        with httpx.Client(trust_env=False) as phone:
            favicon = f"http://{download.authority}/favicon.ico"
            assert phone.get(favicon).status_code == 404
            assert not download.reached and not download.wrong_browser
            for browser in ("CriOS/160.0", "FxiOS/150.0", "EdgiOS/150.0"):
                download.wrong_browser = False
                page = phone.get(
                    download.url,
                    headers={"User-Agent": f"{iphone}{browser} Safari/604"},
                )
                assert page.headers["content-type"].startswith("text/plain")
                assert "open it in Safari" in page.text
                assert time.monotonic() - download.wrong_browser < 5
                assert not download.reached
            for browser in ("Version/26.2 Mobile/15E148 Safari/604.1", "Chrome/159"):
                download.reached = False
                file = phone.get(download.url, headers={"User-Agent": iphone + browser})
                assert file.content == ca.read_bytes()
                # The main window compares this with the visits of phones.
                assert time.monotonic() - download.reached < 5
    finally:
        download.close()


def test_setup_uses_a_fixed_port_and_notices_the_phone(tmp_path, monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setattr(phone_setup, "SETUP_PORT", port)
    ca = certificates(tmp_path, phone_name(tmp_path))[0]
    first = CertificateDownload("127.0.0.1", ca)
    second = None
    try:
        assert f"http://127.0.0.1:{port}/" in first.url
        assert not first.reached
        # Another program holding the port must not prevent setup.
        second = CertificateDownload("127.0.0.1", ca)
        assert second.url.startswith("http://127.0.0.1:")
        assert f":{port}/" not in second.url
        for _ in range(150):
            if first.server.started:
                break
            time.sleep(0.04)
        assert httpx.get(first.url, trust_env=False).is_success
        assert first.reached and not second.reached
    finally:
        first.close()
        if second:
            second.close()
    # Refresh QR reopens the same port, so a firewall rule keeps working.
    again = CertificateDownload("127.0.0.1", ca)
    try:
        assert f":{port}/" in again.url
    finally:
        again.close()
