"""One persistent phone hostname, advertised on the selected adapter only."""

import asyncio
import contextvars
import logging
import re
import secrets
import socket
import threading
import time
from types import SimpleNamespace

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


def home_adapter(available):
    """The entry of the list through which this PC reaches the router, or None."""
    try:
        online = NetworkInformation.get_internet_connection_profile()
        way = online.network_adapter if online else None
        # A cable or Wi-Fi. A phone in the same room cannot come in through a VPN.
        if not way or way.iana_interface_type not in (6, 71):
            return None
        for host in NetworkInformation.get_host_names():
            info = host.i_p_information
            adapter = info.network_adapter if info else None
            if adapter and adapter.network_adapter_id == way.network_adapter_id:
                for label, ip in available.items():
                    if ip == host.canonical_name:
                        return label
    except (OSError, RuntimeError):
        log.warning("Windows does not say which adapter leads to the router")
    return None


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


class Listener(asyncio.IocpProactor):
    """Keep the port open when a visitor is cut off before Windows hands it over.

    Python 3.12 otherwise closes the port for good, and every later phone is refused.
    See https://github.com/python/cpython/issues/93821.
    """

    def accept(self, listener):
        async def patient():
            while True:
                try:
                    return await super(Listener, self).accept(listener)
                except OSError as exc:
                    # Windows reports an early reset as error 64.
                    early = isinstance(
                        exc, (ConnectionResetError, ConnectionAbortedError)
                    )
                    if listener.fileno() < 0 or not (early or exc.winerror == 64):
                        raise

        return asyncio.ensure_future(patient(), loop=self._loop)


visitor = contextvars.ContextVar("visitor", default=None)


class Loop(asyncio.ProactorEventLoop):
    """Tell how each HTTPS greeting ended. asyncio keeps quiet about failed ones."""

    def __init__(self):
        super().__init__(Listener())
        self.watch = None

    async def shutdown_default_executor(self, timeout=None):
        """Do not wait for a lookup of a name that nobody answers. It takes Windows 7 s."""
        self._executor_shutdown_called = True
        if self._default_executor is not None:
            self._default_executor.shutdown(wait=False, cancel_futures=True)

    def call_exception_handler(self, context):
        # Listener already dealt with visitors that were cut off early.
        if getattr(context.get("exception"), "winerror", None) != 64:
            super().call_exception_handler(context)

    def _make_ssl_transport(self, sock, protocol, context, waiter=None, **options):
        make = super()._make_ssl_transport
        if not self.watch or waiter or not options.get("server_side"):
            return make(sock, protocol, context, waiter, **options)
        visit = SimpleNamespace(ip=options["extra"]["peername"][0], host=None)
        waiter = self.create_future()
        waiter.add_done_callback(
            lambda end: end.cancelled() or self.watch(visit, end.exception())
        )
        # Everything that happens on this connection can then find its own visit.
        scope = contextvars.copy_context()
        scope.run(visitor.set, visit)
        return scope.run(make, sock, protocol, context, waiter, **options)


def event_loop():
    return Loop()


class SecureServer(uvicorn.Server):
    """Serve every link that phones were set up with, and notice how far a phone gets.

    A browser sends the name it opened, or no name for a plain address. That decides the
    certificate, so one phone can use the .local link while another uses the address.
    """

    def __init__(self, config, shown, others=None):
        super().__init__(config)
        self.shown = shown
        self.others = others or {}
        self.phones = {}

    def greet(self, tls, name, _context):
        host = (name or self.config.host).rstrip(".").lower()
        if host in self.others:
            tls.context = self.others[host]
        elif host != self.shown:
            return
        visit = visitor.get()
        # A browser on this PC never passes the firewall, so it proves nothing.
        if visit and visit.ip != self.config.host:
            visit.host = host

    def finished(self, visit, error):
        if not visit.host:
            return
        # One phone can trust the certificate of one link and not that of the other.
        phone = self.phones.setdefault(
            (visit.ip, visit.host), SimpleNamespace(opened=0.0, refused=0.0, cut=0.0)
        )
        reason = getattr(error, "reason", None) or ""
        if error is None:
            phone.opened = time.monotonic()
        elif "ALERT" in reason and ("CERTIFICATE" in reason or "_CA" in reason):
            phone.refused = time.monotonic()
        else:
            # Often a spare connection that the browser no longer needed.
            phone.cut = time.monotonic()

    def visits(self):
        """When a phone last came to each link. Another PC says nothing about phones."""
        pcs, times = self.config.app.state.live.watchers, {}
        for (ip, host), phone in list(self.phones.items()):
            if ip not in pcs:
                times[host] = max(times.get(host, 0), *vars(phone).values())
        return times

    def trouble(self):
        """What the last visits say about certificates, and which link they were for."""
        now, found = time.monotonic(), None
        for (_, host), phone in sorted(
            self.phones.items(), key=lambda item: item[1].refused
        ):
            if phone.refused and now - phone.refused < 600:
                if phone.opened < phone.refused:
                    found = "refused", host
                elif phone.opened - phone.refused < 3:
                    # Chrome refuses the certificate each time and then goes on, because
                    # somebody chose to proceed past its warning.
                    found = "bypassed", host
            elif phone.cut and not phone.opened and 10 < now - phone.cut < 600:
                # Once a phone got through, it trusts the certificate. Later cuts are
                # spare connections or gaps in the Wi-Fi.
                found = found or ("unfinished", host)
        return found

    async def startup(self, sockets=None):
        if self.config.ssl is not None:
            self.config.ssl.sni_callback = self.greet
            asyncio.get_running_loop().watch = self.finished
        await super().startup(sockets=sockets)


class PhoneServer(SecureServer):
    """Publish the name only after a successful HTTPS bind. Withdraw it on shutdown."""

    REPEAT = 10

    def __init__(self, config, hostname, shown=None, others=None):
        super().__init__(config, shown or hostname, others)
        self.hostname = hostname
        self.discovery = self.info = self.repeating = None
        self.discovery_error = False
        self.lock = threading.Lock()

    def announce(self):
        ip = self.config.host
        service = "_https._tcp.local."
        info = ServiceInfo(
            service,
            f"{self.hostname.split('.')[0]}.{service}",
            addresses=[socket.inet_aton(ip)],
            port=self.config.port,
            server=self.hostname + ".",
        )
        with self.lock:
            if self.should_exit:
                return
            if self.discovery is not None:
                self.discovery.close()
            self.discovery = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
            if not self.discovery.engine.senders:
                # The adapter dropped a moment ago. zeroconf only writes that to its log.
                raise OSError("No adapter to announce the name on")
            self.info = info
            self.discovery.register_service(info)

    def withdraw(self):
        with self.lock:
            if self.discovery is not None:
                self.discovery.close()

    async def publish(self):
        try:
            await asyncio.to_thread(self.announce)
            self.discovery_error = False
        except Exception:
            if not self.discovery_error:
                log.exception("Could not announce the phone link on this adapter")
            self.discovery_error = True

    async def repeat(self):
        """Keep telling the network where this PC is.

        RFC 6762 asks for silence after a few announcements, because phones can ask.
        Some home routers never pass a question from Wi-Fi on to a wired PC, though.
        A phone that lost its connection there could not find its way back.
        """
        while True:
            await asyncio.sleep(self.REPEAT)
            if self.discovery_error:
                await self.publish()
            elif self.info is not None:
                self.discovery.send(
                    self.discovery.generate_service_broadcast(self.info, None)
                )

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and not self.should_exit:
            await self.publish()
            self.repeating = asyncio.create_task(self.repeat())

    async def serve(self, sockets=None):
        try:
            await super().serve(sockets=sockets)
        finally:
            if self.repeating is not None:
                self.repeating.cancel()
            await asyncio.to_thread(self.withdraw)
