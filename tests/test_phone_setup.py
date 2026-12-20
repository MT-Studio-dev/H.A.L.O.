import ssl
import time

import httpx
import pytest
from fastapi.testclient import TestClient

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
