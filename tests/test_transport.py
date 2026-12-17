"""Exercise a real HTTPS and WebSocket handshake using a process-local trust store."""

import json
import socket
import ssl
import threading
import time

import httpx
import uvicorn
from websockets.sync.client import connect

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
