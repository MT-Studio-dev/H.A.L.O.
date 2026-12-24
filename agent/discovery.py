"""One persistent phone hostname, advertised on the selected adapter only."""

import asyncio
import logging
import re
import secrets
import socket
import time

import uvicorn
from winsdk.windows.networking.connectivity import NetworkInformation
from zeroconf import IPVersion, ServiceInfo, Zeroconf

log = logging.getLogger(__name__)
NAME = re.compile(r"halo-[0-9a-f]{8}\.local")


def phone_name(folder):
    # Store the public name independently of the current IP and adapter.
    path = folder / "phone-name.txt"
    if not path.exists():
        try:
            with path.open("x", encoding="ascii") as file:
                file.write(f"halo-{secrets.token_hex(4)}.local")
        except FileExistsError:
            pass
    name = path.read_text(encoding="ascii").strip()
    if not NAME.fullmatch(name):
        raise ValueError("Invalid saved phone name")
    return name


def network_keys():
    """Don't follow DHCP onto a different Wi-Fi network or unrelated VPN."""
    result = {}
    try:
        for host in NetworkInformation.get_host_names():
            info = host.i_p_information
            adapter = info.network_adapter if info else None
            item = adapter.network_item if adapter else None
            if item and item.network_id.int and adapter.network_adapter_id.int:
                result[host.canonical_name] = (
                    adapter.network_adapter_id.hex + ":" + item.network_id.hex
                )
    except (OSError, RuntimeError):
        log.warning("Windows network identity unavailable")
    return result


def current_address(label, ip, key, available, keys):
    """Prefer the existing address. Only follow one unambiguous replacement."""
    if not key:
        return (label, ip) if available.get(label) == ip else None
    adapter = label.removesuffix("    " + ip)
    valid = [
        (name, addr)
        for name, addr in available.items()
        if name == f"{adapter}    {addr}" and keys.get(addr) == key
    ]
    if (label, ip) in valid:
        return label, ip
    return valid[0] if len(valid) == 1 else None


class SecureServer(uvicorn.Server):
    """Tell a phone that never arrived from one that refused the certificate."""

    SETTLE = 5

    def __init__(self, config):
        super().__init__(config)
        self.arrived = self.trusted = self.refused = 0.0

    def greet(self, tls, _name, _context):
        # Reaching this point proves the address lookup and the network path worked.
        self.arrived = time.monotonic()
        asyncio.get_running_loop().call_later(self.SETTLE, self.settle, tls)

    def settle(self, tls):
        # Python reports a version only once both sides accepted the handshake.
        if tls.version():
            self.trusted = time.monotonic()
        else:
            self.refused = time.monotonic()

    async def startup(self, sockets=None):
        if self.config.ssl is not None:
            self.config.ssl.sni_callback = self.greet
        await super().startup(sockets=sockets)


class PhoneServer(SecureServer):
    """Publish only after a successful HTTPS bind. Withdraw on shutdown."""

    def __init__(self, config, hostname):
        super().__init__(config)
        self.hostname = hostname
        self.discovery = None
        self.discovery_error = False

    def announce(self):
        ip = self.config.host
        service = "_https._tcp.local."
        info = ServiceInfo(
            service,
            f"{self.hostname.split('.')[0]}.{service}",
            addresses=[socket.inet_aton(ip)],
            port=self.config.port,
            server=self.hostname + ".",
            host_ttl=30,
            other_ttl=30,
        )
        self.discovery = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
        self.discovery.register_service(info)

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and not self.should_exit:
            try:
                await asyncio.to_thread(self.announce)
            except Exception:
                self.discovery_error = True
                log.exception("Could not announce the phone link on this adapter")

    async def serve(self, sockets=None):
        try:
            await super().serve(sockets=sockets)
        finally:
            if self.discovery is not None:
                await asyncio.to_thread(self.discovery.close)
