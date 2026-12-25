"""Look up the phone link over real multicast, without leaving this PC."""

import os
import secrets
import socket
import threading
import time
from contextlib import contextmanager, suppress
from unittest.mock import Mock

import pytest
import uvicorn
from zeroconf import AddressResolverIPv4, Zeroconf

from agent import discovery
from agent.discovery import PhoneServer

multicast = pytest.mark.skipif(
    os.getenv("GITHUB_ACTIONS") == "true",
    reason="The zeroconf project reports loopback multicast as unreliable there",
)


def until(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("No change")


@contextmanager
def serving():
    """Run the app's own server, so that starting and stopping are tested as well."""
    name = f"halo-{secrets.token_hex(4)}.local"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        config = uvicorn.Config(
            None, host="127.0.0.1", port=8765, lifespan="off", log_config=None
        )
        server = PhoneServer(config, name)
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            yield server
        finally:
            server.should_exit = True
            worker.join(10)
            assert not worker.is_alive()


def lookup(name):
    """Ask for the address of a .local name, as a phone's browser does."""
    with Zeroconf(interfaces=["127.0.0.1"]) as phone:
        resolver = AddressResolverIPv4(name + ".")
        return resolver.parsed_addresses() if resolver.request(phone, 3000) else []


@multicast
def test_phone_link_is_found_while_serving_and_withdrawn_afterwards():
    with serving() as server:
        until(lambda: server.repeating)
        assert lookup(server.hostname) == ["127.0.0.1"]
    assert lookup(server.hostname) == []


@multicast
def test_name_is_repeated_for_phones_whose_questions_never_arrive(monkeypatch):
    """Seen at home: a router passes the PC's packets to Wi-Fi, but not the reverse."""
    monkeypatch.setattr(PhoneServer, "REPEAT", 0.3)
    group = socket.inet_aton("224.0.0.251") + socket.inet_aton("127.0.0.1")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as phone, serving() as server:
        phone.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        phone.bind(("", 5353))
        phone.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, group)
        until(lambda: server.repeating)
        time.sleep(0.6)
        # Forget the usual announcements at the start. They are over by now.
        phone.setblocking(False)
        with suppress(BlockingIOError):
            while phone.recv(9000):
                pass
        phone.settimeout(0.2)
        heard, end = 0, time.monotonic() + 2
        while time.monotonic() < end:
            try:
                packet = phone.recv(9000)
            except TimeoutError:
                continue
            address = socket.inet_aton("127.0.0.1") in packet
            heard += address and server.hostname[:13].encode() in packet
    assert heard >= 4
    # RFC 6762 recommends two minutes, so one lost packet does no harm.
    assert server.info.host_ttl == 120


def test_a_failed_announcement_is_repeated_until_it_works(monkeypatch):
    monkeypatch.setattr(PhoneServer, "REPEAT", 0.05)
    working, deaf = Mock(), Mock()
    # zeroconf does not complain when no adapter could join. It just reaches nobody.
    deaf.engine.senders = []
    monkeypatch.setattr(
        discovery, "Zeroconf", Mock(side_effect=[OSError("busy"), deaf, working])
    )
    monkeypatch.setattr(discovery, "log", log := Mock())
    with serving() as server:
        until(lambda: server.discovery is working and not server.discovery_error)
        until(lambda: working.send.call_count > 1)
        working.close.assert_not_called()
    working.close.assert_called_once()
    log.exception.assert_called_once()
