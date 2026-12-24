"""Exercise a real HTTPS and WebSocket handshake using a process-local trust store."""

import json
import socket
import ssl
import threading
import time
from contextlib import contextmanager

import httpx
import pytest
import uvicorn
from websockets.sync.client import connect

from agent import host
from agent.discovery import PhoneServer, SecureServer, phone_name
from agent.host import certificates
from agent.server import API, make_app
from agent.store import Store


def test_loopback_tls(tmp_path):
    store = Store(tmp_path)
    ip = "127.0.0.1"
    ca, leaf, key = certificates(tmp_path, ip)
    client_context = ssl.create_default_context(cadata=ca.read_bytes())
    with socket.socket() as sock:
        sock.bind((ip, 0))
        origin = f"https://{ip}:{sock.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                make_app(store, origin),
                access_log=False,
                ssl_keyfile=str(key),
                ssl_certfile=str(leaf),
                ws="websockets-sansio",
                proxy_headers=False,
            )
        )
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with httpx.Client(
                verify=client_context, trust_env=False, base_url=origin
            ) as http:
                headers = {"Origin": origin, "X-Halo": "dock"}
                r = http.post(
                    API + "/pair",
                    headers=headers,
                    json={"code": store.issue([]), "name": "TLS check"},
                )
                assert r.status_code == 200
                assert http.get(API + "/status").is_success
                cookie = "__Host-halo=" + http.cookies["__Host-halo"]
                with connect(
                    origin.replace("https://", "wss://") + API + "/live",
                    ssl=client_context,
                    proxy=None,
                    origin=origin,
                    additional_headers={"Cookie": cookie},
                ) as ws:
                    a = json.loads(ws.recv(timeout=8))
                    b = json.loads(ws.recv(timeout=8))
                    assert a["time"] < b["time"] and b["host"]
        finally:
            server.should_exit = True
            worker.join(timeout=7)


def test_phone_cookie_follows_https_and_websocket_to_another_ip(tmp_path, monkeypatch):
    """Change the resolved address and restart the agent, keeping one browser."""
    name = phone_name(tmp_path)
    first, second = "127.0.0.2", "127.0.0.3"
    with socket.socket() as probe:
        probe.bind((first, 0))
        port = probe.getsockname()[1]
    origin = f"https://{name}:{port}"
    ca, _, _ = certificates(tmp_path, name)
    trusted = ssl.create_default_context(cadata=ca.read_bytes())
    headers = {"Origin": origin, "X-Halo": "dock"}
    lookup = socket.getaddrinfo
    announced = []
    monkeypatch.setattr(
        PhoneServer, "announce", lambda s: announced.append(s.config.host)
    )

    @contextmanager
    def serve(ip):
        store = Store(tmp_path)
        monkeypatch.setattr(host, "addresses", lambda: {"test": ip})

        def resolve(address, *args, **kwargs):
            target = ip if address in (name, name.encode()) else address
            return lookup(target, *args, **kwargs)

        monkeypatch.setattr(socket, "getaddrinfo", resolve)
        server, url, root = host.create_server(store, ip, port, stable=True)
        assert root == ca and url == origin
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(220):
                if server.started and ip in announced:
                    break
                time.sleep(0.05)
            assert server.started and ip in announced
            yield store
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()

    with httpx.Client(
        verify=trusted, trust_env=False, base_url=origin, timeout=12
    ) as http:
        with serve(first) as store:
            http.post(
                API + "/pair",
                headers=headers,
                json={"code": store.issue(["integrations"]), "name": "Test phone"},
            ).raise_for_status()
            device = http.get(API + "/status").raise_for_status().json()["device"]
        with serve(second) as store:
            assert store.pending is None
            result = http.get(API + "/status").raise_for_status().json()["device"]
            assert result == device and len(store.devices()) == 1
            assert (
                http.get(
                    API + "/status", headers={"Host": f"{first}:{port}"}
                ).status_code
                == 403
            )
            with connect(
                origin.replace("https://", "wss://") + API + "/live",
                ssl=trusted,
                proxy=None,
                origin=origin,
                additional_headers={
                    "Cookie": "__Host-halo=" + http.cookies["__Host-halo"]
                },
            ) as ws:
                assert json.loads(ws.recv(timeout=12))["time"] > 0
            store.revoke(device["id"])
            assert http.get(API + "/status").status_code == 401


def test_server_tells_refused_certificates_from_phones_that_never_arrive(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(SecureServer, "SETTLE", 0.3)
    ip = "127.0.0.1"
    monkeypatch.setattr(host, "addresses", lambda: {"Test    " + ip: ip})
    ca, leaf, key = certificates(tmp_path, ip)
    with socket.socket() as sock:
        sock.bind((ip, 0))
        port = sock.getsockname()[1]
        server = SecureServer(
            uvicorn.Config(
                make_app(Store(tmp_path), f"https://{ip}:{port}"),
                access_log=False,
                log_config=None,
                ssl_keyfile=str(key),
                ssl_certfile=str(leaf),
            )
        )
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()

        def until(check):
            for _ in range(200):
                if check():
                    return
                time.sleep(0.05)
            raise AssertionError("No change")

        def visit(context):
            with (
                socket.create_connection((ip, port), 5) as raw,
                context.wrap_socket(raw, server_hostname=ip),
            ):
                pass

        try:
            until(lambda: server.started)
            # Something that connects without starting HTTPS is not a phone.
            socket.create_connection((ip, port), 5).close()
            time.sleep(0.5)
            assert server.arrived == server.refused == server.trusted == 0
            for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
                before = server.refused
                stranger = ssl.create_default_context()
                stranger.maximum_version = version
                with pytest.raises(ssl.SSLCertVerificationError):
                    visit(stranger)
                until(lambda before=before: server.refused > before)
                assert server.arrived and not server.trusted
            visit(ssl.create_default_context(cadata=ca.read_bytes()))
            until(lambda: server.trusted > server.refused)
        finally:
            server.should_exit = True
            worker.join(timeout=7)


def test_phone_links_always_record_contact(tmp_path, monkeypatch):
    ip = "192.168.20.5"
    monkeypatch.setattr(host, "addresses", lambda: {"Ethernet    " + ip: ip})
    for stable in (True, False):
        server, _, _ = host.create_server(Store(tmp_path), ip, stable=stable)
        assert isinstance(server, SecureServer)
