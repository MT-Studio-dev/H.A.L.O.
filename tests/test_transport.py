"""Exercise a real HTTPS and WebSocket handshake using a process-local trust store."""

import asyncio
import json
import socket
import ssl
import struct
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import uvicorn
from cryptography import x509
from websockets.sync.client import connect

from agent import host
from agent.discovery import PhoneServer, SecureServer, phone_name
from agent.host import certificates, listening
from agent.server import API, make_app
from agent.store import Store


def test_loopback_tls(tmp_path):
    store = Store(tmp_path)
    ip = "127.0.0.1"
    ca, leaf, key = certificates(tmp_path, ip)
    # The clock of the phone may be hours behind.
    earlier = datetime.now(UTC) - timedelta(hours=20)
    for certificate in (
        x509.load_der_x509_certificate(ca.read_bytes()),
        x509.load_pem_x509_certificate(leaf.read_bytes()),
    ):
        assert certificate.not_valid_before_utc < earlier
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
            for _ in range(400):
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


PHONE = "127.0.0.9"  # Another address than the server's, as a real phone has.


def until(check, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("No change")


def free_port(ip):
    with socket.socket() as probe:
        probe.bind((ip, 0))
        return probe.getsockname()[1]


@contextmanager
def running(server):
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        until(lambda: server.started)
        yield
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        assert not worker.is_alive()


def greeting(context, name):
    """The first packet of a browser that then goes away."""
    outgoing = ssl.MemoryBIO()
    browser = context.wrap_bio(ssl.MemoryBIO(), outgoing, server_hostname=name)
    with pytest.raises(ssl.SSLWantReadError):
        browser.do_handshake()
    return outgoing.read()


def visit(server, context, name, source=PHONE):
    address = (server.config.host, server.config.port)
    with (
        socket.create_connection(address, 5, source_address=(source, 0)) as raw,
        context.wrap_socket(raw, server_hostname=name),
    ):
        pass


@pytest.fixture
def links(tmp_path, monkeypatch):
    """Create servers for one PC address, without announcing its name."""
    ip = "127.0.0.2"
    port = free_port(ip)
    monkeypatch.setattr(host, "addresses", lambda: {"test": ip})
    monkeypatch.setattr(PhoneServer, "announce", lambda _self: None)
    store = Store(tmp_path)

    def create(stable, **options):
        return host.create_server(store, ip, port, stable=stable, **options)[0]

    create.store, create.ip, create.port = store, ip, port
    create.name = phone_name(tmp_path)
    create.trust = lambda address: ssl.create_default_context(
        cadata=certificates(tmp_path, address)[0].read_bytes()
    )
    return create


def test_server_notices_how_far_a_phone_gets(links):
    server = links(stable=False)
    trusted, stranger = links.trust(links.ip), ssl.create_default_context()
    careless = ssl._create_unverified_context()
    with running(server):
        # Something that connects without starting HTTPS is not a phone.
        socket.create_connection((links.ip, links.port), 5).close()
        # A browser on this PC never passes the firewall, so it proves nothing.
        visit(server, trusted, links.ip, source=links.ip)
        time.sleep(0.3)
        assert not server.visits() and not server.phones and not server.trouble()
        for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
            server.phones.clear()
            stranger.maximum_version = version
            with pytest.raises(ssl.SSLCertVerificationError):
                visit(server, stranger, links.ip)
            until(server.trouble)
            assert server.trouble() == ("refused", links.ip)
        assert time.monotonic() - server.visits()[links.ip] < 5
        # Seen on a real phone: Chrome refuses, then goes on past the warning every time.
        visit(server, careless, links.ip)
        until(lambda: server.trouble() == ("bypassed", links.ip))
        # Another phone that trusts the certificate changes nothing for this one.
        visit(server, trusted, links.ip, source="127.0.0.8")
        until(lambda: len(server.phones) == 2)
        assert server.trouble() == ("bypassed", links.ip)
        # After its setup the phone no longer refuses anything.
        android = server.phones[PHONE, links.ip]
        android.refused -= 5
        visit(server, trusted, links.ip)
        assert not server.trouble()
        # A spare connection that is dropped says nothing while others work.
        with socket.create_connection(
            (links.ip, links.port), 5, source_address=(PHONE, 0)
        ) as raw:
            raw.sendall(greeting(trusted, links.ip))
        until(lambda: android.cut)
        android.refused, android.opened = 0.0, android.opened - 60
        android.cut -= 11
        assert not server.trouble()
        # A phone that never got through may show a warning. Give it a moment first.
        android.opened = 0.0
        assert server.trouble() == ("unfinished", links.ip)
        android.cut += 11
        assert not server.trouble()


def test_visits_of_another_pc_say_nothing_about_phones(links):
    """Otherwise a PC that is watched would hide its advice for setting up a phone."""
    server, trusted = links(stable=False), links.trust(links.ip)
    link, pc = f"https://{links.ip}:{links.port}", "127.0.0.8"
    with running(server):
        visit(server, trusted, links.ip)
        until(server.visits)
        phone = server.visits()
        time.sleep(0.05)
        # A PC that adds this one connects before it says what it is.
        visit(server, trusted, links.ip, source=pc)
        until(lambda: len(server.phones) == 2)
        assert server.visits()[links.ip] > phone[links.ip]
        # Its session may have ended long ago. It keeps asking all the same.
        wire = httpx.HTTPTransport(verify=trusted, local_address=pc)
        with httpx.Client(transport=wire, base_url=link) as http:
            assert http.get(API + "/summary").status_code == 401
        assert server.visits() == phone


def test_only_a_phone_counts_as_showing_the_dock(links):
    """The PC stays awake for phones, and not for a browser on the PC itself."""
    server = links(stable=False)
    live = server.config.app.state.live
    origin = f"https://{links.ip}:{links.port}"
    cookie = "__Host-halo=" + links.store.add("Test", [])
    with running(server):
        for source, counts in ((links.ip, False), (PHONE, True)):
            sock = socket.create_connection(
                (links.ip, links.port), 5, source_address=(source, 0)
            )
            with connect(
                origin.replace("https", "wss") + API + "/live",
                sock=sock,
                ssl=links.trust(links.ip),
                proxy=None,
                origin=origin,
                additional_headers={"Cookie": cookie},
            ) as ws:
                for _ in range(2):
                    assert json.loads(ws.recv(timeout=12))["time"] > 0
            assert (live.phone_seen > 0) == counts


def test_both_links_work_at_once_with_their_own_certificate_and_pairing(
    links, monkeypatch, caplog
):
    """An iPhone can use the name while an Android phone uses the address."""
    caplog.set_level("INFO", "agent.connection")
    # The address link was never set up, so nobody can be using it yet.
    assert not links(stable=True).others
    lookup = socket.getaddrinfo
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda address, *a, **k: lookup(
            links.ip if address in (links.name, links.name.encode()) else address,
            *a,
            **k,
        ),
    )
    for stable in (False, True):
        server = links(stable=stable, known=["127.0.0.7", links.ip])
        shown, other = (links.name, links.ip)[:: 1 if stable else -1]
        assert server.shown == shown and list(server.others) == [other]
        origins = [f"https://{h}:{links.port}" for h in (shown, other)]
        with running(server):
            for address, origin in zip((shown, other), origins):
                # Each certificate names one link, and the phone trusts only that one.
                trusted = links.trust(address)
                with httpx.Client(
                    verify=trusted, trust_env=False, base_url=origin, timeout=12
                ) as phone:
                    body = {"code": links.store.issue([]), "name": address[-9:]}
                    phone.post(
                        API + "/pair",
                        headers={"Origin": origin, "X-Halo": "dock"},
                        json=body,
                    ).raise_for_status()
                    reply = phone.get(API + "/status").raise_for_status()
                    # Links that no phone was set up with are not offered.
                    assert sorted(reply.json()["links"]) == sorted(origins)
                    live = origin.replace("https", "wss")
                    policy = reply.headers["content-security-policy"]
                    assert policy.endswith(f"connect-src 'self' {live}")
                    cookie = "__Host-halo=" + phone.cookies["__Host-halo"]
                    # A page of one link must not act on the other.
                    foreign = next(o for o in origins if o != origin)
                    refused = phone.post(
                        API + "/forget",
                        headers={"Origin": foreign, "X-Halo": "dock"},
                        json={},
                    )
                    assert refused.status_code == 403
                    with connect(
                        live + API + "/live",
                        ssl=trusted,
                        proxy=None,
                        origin=origin,
                        additional_headers={"Cookie": cookie},
                    ) as ws:
                        assert json.loads(ws.recv(timeout=12))["time"] > 0
            assert (
                httpx.get(
                    origins[0] + "/",
                    verify=links.trust(shown),
                    headers={"Host": f"127.0.0.7:{links.port}"},
                    trust_env=False,
                ).status_code
                == 403
            )

    # The log tells later which link was lost, and when.
    diary = [r.getMessage() for r in caplog.records if r.name == "agent.connection"]
    assert sum("connected through https://" in line for line in diary) == 4
    assert sum("left after" in line for line in diary) == 4


@pytest.mark.parametrize("damage", ["server.pem", "private.key", "phone-name.txt"])
def test_a_damaged_file_of_one_link_does_not_stop_the_other(links, damage):
    folder = links.store.folder
    for address in (links.name, links.ip):
        certificates(folder, address)
    for stable in (True, False):
        other = links.ip if stable else links.name
        path = folder / "tls" / other / damage
        if damage == "phone-name.txt":
            if stable:
                continue
            path = folder / damage
        good = path.read_bytes()
        path.write_bytes(b"")
        server = links(stable=stable)
        assert not server.others and server.shown != other
        path.write_bytes(good)
        assert list(links(stable=stable).others) == [other]


def test_one_wrong_byte_in_the_other_link_is_harmless_too(links):
    """cryptography has an error of its own for this, which is not a ValueError."""
    for address in (links.name, links.ip):
        certificates(links.store.folder, address)
    path = links.store.folder / "tls" / links.ip / "server.pem"
    data = bytearray(ssl.PEM_cert_to_DER_cert(path.read_text()))
    data[12] ^= 1
    path.write_text(ssl.DER_cert_to_PEM_cert(bytes(data)))
    with pytest.raises(x509.InvalidVersion):
        certificates(links.store.folder, links.ip)
    server = links(stable=True)
    assert server.shown == links.name and not server.others


def test_a_link_from_another_known_network_is_offered_once_set_up(links):
    certificates(links.store.folder, "192.168.20.9")
    server = links(stable=True, known=["192.168.20.9", "192.168.20.10"])
    with running(server):
        name = f"https://{links.name}:{links.port}"
        with httpx.Client(
            verify=links.trust(links.name),
            trust_env=False,
            base_url=f"https://{links.ip}:{links.port}",
            headers={
                "Host": f"{links.name}:{links.port}",
                "Origin": name,
                "X-Halo": "dock",
            },
        ) as phone:
            extensions = {"sni_hostname": links.name}
            phone.post(
                API + "/pair",
                json={"code": links.store.issue([]), "name": "Phone"},
                extensions=extensions,
            ).raise_for_status()
            token = next(iter(phone.cookies.jar)).value
            reply = phone.get(
                API + "/status",
                headers={"Cookie": "__Host-halo=" + token},
                extensions=extensions,
            ).raise_for_status()
            assert reply.json()["links"] == [
                name,
                f"https://192.168.20.9:{links.port}",
            ]


def test_visitors_cut_off_early_do_not_close_the_port(links, monkeypatch):
    """Python 3.12 closes the port for good after one of them, with no other sign."""
    loops, startup = [], SecureServer.startup

    async def remember(self, sockets=None):
        loops.append(asyncio.get_running_loop())
        await startup(self, sockets)

    monkeypatch.setattr(SecureServer, "startup", remember)
    server = links(stable=False)
    trusted = links.trust(links.ip)
    hello = greeting(trusted, links.ip)
    with running(server):
        assert listening(server)
        for _ in range(12):
            # A busy moment on the PC, in which a page opens and is closed again.
            loops[0].call_soon_threadsafe(time.sleep, 0.08)
            time.sleep(0.02)
            sockets = [
                socket.create_connection((links.ip, links.port), 2) for _ in range(6)
            ]
            for item in sockets:
                item.sendall(hello)
                item.setsockopt(
                    socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0)
                )
            for item in sockets:
                item.close()
            time.sleep(0.1)
        assert listening(server)
        visit(server, trusted, links.ip)
        until(lambda: server.phones and not server.trouble())
        # The panel's own check sees a port that closed for any other reason.
        loops[0].call_soon_threadsafe(server.servers[0].close)
        until(lambda: not listening(server))
