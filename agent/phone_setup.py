"""Temporary public-certificate delivery and private HTTPS proxy settings."""

import hashlib
import json
import re
import secrets
import socket
import threading
import time

import uvicorn
from starlette.responses import Response

from .discovery import event_loop

LIFETIME = 180
# A fixed port, so that a firewall rule for ports instead of the program can cover it.
SETUP_PORT = 8766
TAILSCALE = "Tailscale Serve   ·   Managed HTTPS"
# These iPhone browsers save the file without offering to install it.
NOT_SAFARI = re.compile(rb"CriOS|FxiOS|EdgiOS")
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def serve_origin(value):
    """Only accept the HTTPS origin of an explicitly configured Serve proxy."""
    if not isinstance(value, str):
        raise TypeError("Missing HTTPS address")
    origin = value.strip().lower().removesuffix("/")
    if not re.fullmatch(rf"https://{LABEL}\.{LABEL}\.ts\.net(?::8765)?", origin):
        raise ValueError(
            "Enter the private https://device.network.ts.net address from Tailscale Serve, including :8765 if shown."
        )
    return origin


def saved_serve(folder):
    try:
        return serve_origin(
            json.loads((folder / "connection.json").read_text(encoding="utf-8"))[
                "serve"
            ]
        )
    except (OSError, KeyError, ValueError, TypeError):
        return None


class CertificateDownload:
    """A temporary listener containing one public DER certificate, no app or API."""

    def __init__(self, ip, ca, previous=None):
        self.reached = self.wrong_browser = False
        self.data = ca.read_bytes()
        self.fingerprint = hashlib.sha256(self.data).hexdigest().upper()
        # Android shows only the file name, so tell the certificates apart by name.
        self.path = f"/{secrets.token_urlsafe(20)}/HALO-{ca.parent.name}.cer"
        self.expires = time.monotonic() + LIFETIME
        self.socket = socket.socket()
        try:
            try:
                self.socket.bind((ip, SETUP_PORT))
            except OSError:
                self.socket.bind((ip, 0))
            self.authority = f"{ip}:{self.socket.getsockname()[1]}"
            scheme = "https" if previous else "http"
            self.url = f"{scheme}://{self.authority}{self.path}"
            tls = {}
            if previous:
                tls = {
                    "ssl_certfile": str(previous / "server.pem"),
                    "ssl_keyfile": str(previous / "private.key"),
                }
            self.server = uvicorn.Server(
                uvicorn.Config(
                    self.respond,
                    host=ip,
                    port=self.socket.getsockname()[1],
                    lifespan="off",
                    ws="none",
                    interface="asgi3",
                    access_log=False,
                    proxy_headers=False,
                    log_config=None,
                    timeout_keep_alive=1,
                    timeout_graceful_shutdown=1,
                    loop=event_loop,
                    **tls,
                )
            )
            self.worker = threading.Thread(target=self.run, daemon=True)
            self.worker.start()
        except Exception:
            self.socket.close()
            raise

    def run(self):
        try:
            self.server.run(sockets=[self.socket])
        finally:
            self.socket.close()

    async def respond(self, scope, receive, send):
        headers = dict(scope["headers"])
        if (
            scope["method"] not in ("GET", "HEAD")
            or scope["path"] != self.path
            or headers.get(b"host") != self.authority.encode()
            or time.monotonic() >= self.expires
        ):
            response = Response(status_code=404)
        elif NOT_SAFARI.search(headers.get(b"user-agent", b"")):
            self.wrong_browser = time.monotonic()
            response = Response(
                "On iPhone, this certificate installs from Safari.\n\n"
                "Copy this page's address and open it in Safari.",
                media_type="text/plain",
                headers={"Cache-Control": "no-store"},
            )
        else:
            self.reached = time.monotonic()
            response = Response(
                self.data,
                media_type="application/x-x509-ca-cert",
                headers={
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                },
            )
        await response(scope, receive, send)

    def close(self):
        self.expires = 0
        self.server.should_exit = True
        self.worker.join(timeout=2)
