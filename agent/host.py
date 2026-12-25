"""Loopback by default. Phone access binds to one explicitly selected IP over TLS."""

import argparse
import datetime as dt
import ipaddress
import json
import logging
import re
import socket
import ssl

import psutil
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from .discovery import NAME, PhoneServer, SecureServer, event_loop, phone_name
from .phone_setup import serve_origin
from .server import make_app
from .store import GRANTS, Store
from .telemetry import VIRTUAL

log = logging.getLogger(__name__)
LOCAL = "This PC only"
PORT = 8765
IDENTITY = re.compile(r"[a-f0-9]{32}:[a-f0-9]{32}")


def port_listeners(ip, port=PORT):
    """Find existing local listeners without connecting to them."""
    try:
        return [
            entry.pid
            for entry in psutil.net_connections(kind="tcp4")
            if entry.status == psutil.CONN_LISTEN
            and entry.laddr.port == port
            and entry.laddr.ip in (ip, "0.0.0.0")
        ]
    except (psutil.Error, OSError):
        return []


def port_in_use(ip, port=PORT):
    return bool(port_listeners(ip, port))


def port_owner(ip, port=PORT):
    """The program to close, or None when Windows does not say."""
    for pid in port_listeners(ip, port):
        try:
            return psutil.Process(pid).exe() or None
        except (psutil.Error, OSError):
            continue
    return None


def listening(server):
    """The port can close while the server around it still looks fine."""
    return any(sock.fileno() >= 0 for group in server.servers for sock in group.sockets)


def lan_address(ip):
    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(
        addr in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
    )


def addresses():
    result = {LOCAL: "127.0.0.1"}
    stats = psutil.net_if_stats()
    # A phone can rarely reach a virtual machine's adapter. List those last.
    adapters = sorted(
        psutil.net_if_addrs().items(), key=lambda a: a[0].lower().startswith(VIRTUAL)
    )
    for name, items in adapters:
        if name not in stats or not stats[name].isup:
            continue
        for item in items:
            if item.family != socket.AF_INET:
                continue
            if lan_address(item.address):
                result[f"{name}    {item.address}"] = item.address
    return result


def preference(folder):
    """The saved label, address and network, and whether to show the .local link."""
    try:
        pref = json.loads((folder / "connection.json").read_text(encoding="utf-8"))
        label, ip = pref["label"], pref["ip"]
        name = pref.get("hostname")
        key = pref.get("network")
        if name is not None:
            if not NAME.fullmatch(name) or not IDENTITY.fullmatch(key):
                raise ValueError("Missing network identity")
            if (folder / "phone-name.txt").read_text(encoding="ascii").strip() != name:
                raise ValueError("Phone link changed")
        if (
            isinstance(label, str)
            and isinstance(ip, str)
            and lan_address(ip)
            and label.endswith("    " + ip)
            and (folder / "tls" / (name or ip) / "HALO-Root.cer").is_file()
        ):
            known = isinstance(key, str) and IDENTITY.fullmatch(key)
            return label, ip, key if known else None, bool(name)
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return LOCAL, "127.0.0.1", None, False


def saved_connection(folder):
    return preference(folder)[:2]


def other_networks(folder):
    """Networks the user confirmed earlier, such as Wi-Fi when a cable is in use."""
    try:
        saved = json.loads((folder / "connection.json").read_text(encoding="utf-8"))
        return [
            (label, ip, key)
            for label, ip, key in saved["others"]
            if lan_address(ip)
            and label.endswith("    " + ip)
            and IDENTITY.fullmatch(key)
        ]
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return []


def remember_connection(
    folder, label, ip, network=None, serve=None, others=(), stable=True
):
    path = folder / "connection.json"
    if label == LOCAL and not serve:
        path.unlink(missing_ok=True)
    else:
        temp = path.with_suffix(".tmp")
        data = {"serve": serve_origin(serve)} if serve else {"label": label, "ip": ip}
        if network:
            data.update(network=network, others=list(others))
            if stable:
                data["hostname"] = phone_name(folder)
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(path)


def choose_connection(folder, networks, resume_ip=None, adapter=None):
    if resume_ip is None:
        return saved_connection(folder)
    for label, ip in networks.items():
        if ip == resume_ip and (not adapter or label == f"{adapter}    {ip}"):
            return label, ip
    if (
        adapter
        and lan_address(resume_ip)
        and (folder / "tls" / resume_ip / "HALO-Root.cer").is_file()
    ):
        return f"{adapter}    {resume_ip}", resume_ip
    return LOCAL, "127.0.0.1"


def certificates(folder, address):
    dns = bool(NAME.fullmatch(address))
    identity = address if dns else str(ipaddress.IPv4Address(address))
    base = folder / "tls" / identity
    base.mkdir(exist_ok=True, parents=True)
    ca, crt, key = base / "HALO-Root.cer", base / "server.pem", base / "private.key"
    now = dt.datetime.now(dt.UTC)
    if (
        ca.exists()
        and crt.exists()
        and key.exists()
        and x509.load_pem_x509_certificate(crt.read_bytes()).not_valid_after_utc > now
    ):
        return ca, crt, key

    def subject(name):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])

    def builder(name, issuer, public, root):
        return (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer)
            .public_key(public)
            .serial_number(x509.random_serial_number())
            # The clock of a phone or another PC can be hours behind this one.
            .not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=366 if root else 365))
            .add_extension(
                x509.BasicConstraints(ca=root, path_length=0 if root else None),
                critical=True,
            )
            .add_extension(
                x509.KeyUsage(
                    True, False, False, False, False, root, root, False, False
                ),
                True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), False)
        )

    # The signing key exists for this single certificate and is never written to disk.
    issuer = subject("H.A.L.O. local · " + address)
    signer = ec.generate_private_key(ec.SECP256R1())
    root = builder(issuer, issuer, signer.public_key(), True).sign(
        signer, hashes.SHA256()
    )
    private = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        builder(subject(address), issuer, private.public_key(), False)
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName(address)
                    if dns
                    else x509.IPAddress(ipaddress.ip_address(address))
                ]
            ),
            False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
            False,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(signer, hashes.SHA256())
    )
    key.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    ca.write_bytes(root.public_bytes(serialization.Encoding.DER))
    crt.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    return ca, crt, key


def tls_context(certificate, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    return context


def create_server(store, ip, port=PORT, *, stable=False, serve=None, known=()):
    if ip not in addresses().values():
        raise ValueError("Select an available private or VPN address")
    if serve and (ip != "127.0.0.1" or stable):
        raise ValueError("Managed HTTPS requires a loopback-only listener")
    tls = store.folder / "tls"

    def link(host):
        return f"https://{host}:{port}"

    def used(host):
        return (tls / host / "server.pem").is_file()

    name = ca = None
    files, others, secure = {}, {}, {}
    url = serve_origin(serve) if serve else f"http://{ip}:{port}"
    if ip != "127.0.0.1":
        shown = name = phone_name(store.folder) if stable else None
        shown = shown or ip
        files[shown] = certificates(store.folder, shown)
        # A phone may still use the other link. Keep it working once it has been set up,
        # but never let a damaged file of that link stop this one.
        try:
            if stable:
                other = ip
            elif (store.folder / "phone-name.txt").exists():
                other = name = phone_name(store.folder)
            else:
                other = None
            if other and used(other):
                extra = certificates(store.folder, other)
                others[other] = tls_context(*extra[1:])
                files[other] = extra
        except Exception:
            log.warning("The other phone link is not available", exc_info=True)
        ca, certificate, key = files[shown]
        secure = {"ssl_certfile": str(certificate), "ssl_keyfile": str(key)}
        url = link(shown)
    config = uvicorn.Config(
        make_app(
            store,
            url,
            also=[link(host) for host in files if link(host) != url],
            elsewhere=[link(host) for host in known if host != ip and used(host)],
        ),
        host=ip,
        port=port,
        proxy_headers=False,
        access_log=False,
        log_config=None,
        ws="websockets-sansio",
        ws_max_size=1024,
        timeout_graceful_shutdown=3,
        loop=event_loop,
        **secure,
    )
    if not files:
        return uvicorn.Server(config), url, ca
    if name in files:
        server = PhoneServer(config, name, shown, others)
    else:
        server = SecureServer(config, shown, others)
    return server, url, ca


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ip", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--stable", action="store_true", help="Advertise a stable .local address"
    )
    parser.add_argument("--grant", choices=GRANTS, nargs="*", default=["control"])
    args = parser.parse_args()
    store = Store()
    server, url, ca = create_server(store, args.ip, args.port, stable=args.stable)
    print(url, flush=True)
    if ca:
        print("Transfer only this public certificate to the phone:", ca)
    print("One-time code (3 minutes)", store.issue(args.grant), flush=True)
    server.run()
