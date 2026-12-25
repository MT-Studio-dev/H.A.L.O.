"""Show other PCs that run H.A.L.O. on the phones of this one. Monitoring only."""

import asyncio
import base64
import hashlib
import ipaddress
import json
import re
import secrets
import ssl
from urllib.parse import urlsplit

import httpx

from .discovery import NAME

API = "/api/v1"
COOKIE = "__Host-halo"
READINGS = ("uptime", "cpu", "gpu", "ram", "cpuTemp", "gpuTemp")


def pc_link(text):
    """The link as the other PC shows it. The scheme and the port may be left out."""
    address = text.strip().lower().rstrip("/")
    if "://" not in address:
        address = "https://" + address
    try:
        parts = urlsplit(address)
        host, port = parts.hostname or "", parts.port or 8765
        if not NAME.fullmatch(host):
            host = str(ipaddress.IPv4Address(host))
        plain = f"https://{host}"
        valid = address in (plain, f"{plain}:{port}")
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            "Enter the link that H.A.L.O. shows on the other PC, for example https://192.168.1.20:8765."
        )
    return f"{plain}:{port}"


def mark(certificate):
    """Sixteen characters that stand for one certificate. Nobody can imitate 80 bits."""
    return base64.b32encode(hashlib.sha256(certificate).digest()).decode()[:16]


def pc_code(digits, certificate):
    """What to type on the other PC: the one-time code and the mark of this PC."""
    name = mark(certificate)
    groups = (digits[:4], digits[4:], *(name[i : i + 4] for i in range(0, 16, 4)))
    return " ".join(groups)


def read_code(text):
    plain = re.sub(r"[^0-9A-Z]", "", text.upper())
    # A mark has no 0, 1 or 8, so these can only be misread letters.
    name = plain[8:].translate(str.maketrans("018", "OIB"))
    if not re.fullmatch("[0-9]{8}[A-Z2-7]{16}", plain[:8] + name):
        raise ValueError(
            "Enter the whole code from Other PCs on the other PC. It has six groups of four characters."
        )
    return plain[:8], name


def trusting(certificate):
    """Trust this one certificate, and only for the name or address that it carries."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=certificate)
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return context


def connection(link, certificate, token=""):
    return httpx.AsyncClient(
        base_url=link,
        verify=trusting(certificate),
        trust_env=False,
        timeout=5,
        headers={
            "Origin": link,
            "X-Halo": "dock",
            "Accept-Encoding": "identity",
            **({"Cookie": f"{COOKIE}={token}"} if token else {}),
        },
    )


async def ask(http, method, path, body=None):
    """One short answer. The other PC may be hostile, so never unpack or keep more."""
    http.cookies.clear()
    raw = b""
    async with (
        asyncio.timeout(5),
        http.stream(method, API + path, json=body) as reply,
    ):
        async for part in reply.aiter_raw():
            raw += part
            if len(raw) > 4096:
                raise ValueError("Too long")
    return reply, raw


def add_pc(link, code, name):
    """Pair with the PC that made this code. Any other one gets no more than a greeting."""
    digits, expected = read_code(code)
    where = urlsplit(link)
    certificate = ssl.PEM_cert_to_DER_cert(
        ssl.get_server_certificate((where.hostname, where.port), timeout=5)
    )
    if not secrets.compare_digest(mark(certificate), expected):
        raise ValueError(
            "The code does not belong to the PC at this link. Check both on the other PC."
        )

    async def redeem():
        async with connection(link, certificate) as http:
            body = {"code": digits, "name": name, "pc": True}
            return await ask(http, "POST", "/pair", body)

    reply, raw = asyncio.run(redeem())
    if reply.status_code == 429:
        raise ValueError("Too many attempts. Wait a minute, then try again.")
    if reply.status_code != 200:
        raise ValueError(
            "This code is no longer valid. Create a new one on the other PC."
        )
    return str(json.loads(raw)["host"]), {
        "link": link,
        "token": reply.cookies[COOKIE],
        "certificate": base64.b64encode(certificate).decode(),
    }


def saved_connection(pc):
    return connection(
        pc_link(pc["link"]), base64.b64decode(pc["certificate"]), pc["token"]
    )


def leave_pc(pc):
    """End the session on the other PC as well, if it answers."""

    async def forget():
        async with saved_connection(pc) as http:
            return (await ask(http, "POST", "/forget", {}))[0]

    return asyncio.run(forget()).status_code in (200, 401)


def readings(raw):
    """Only plain numbers reach a phone, whatever the other PC sends."""
    values = json.loads(raw)
    return {
        key: values[key]
        for key in READINGS
        if type(values.get(key)) in (int, float) and -1e9 < values[key] < 1e9
    }


async def follow(target, name, pc, period):
    target[name] = {"state": "Connecting"}
    try:
        http = saved_connection(pc)
    except Exception:  # noqa: BLE001 - damaged settings
        target[name] = {"state": "Renew"}
        return
    async with http:
        while True:
            wait = period
            try:
                reply, raw = await ask(http, "GET", "/summary")
                if reply.status_code in (401, 403):
                    target[name], wait = {"state": "Renew"}, 60
                else:
                    reply.raise_for_status()
                    target[name] = {"state": "Live", **readings(raw)}
            except Exception as exc:  # noqa: BLE001 - an old reading must never stay on screen
                strange = "CERTIFICATE_VERIFY_FAILED" in str(exc)
                target[name] = {"state": "Stranger" if strange else "Offline"}
            await asyncio.sleep(wait)


async def watch_pcs(cfg, data, refresh=1, period=3):
    """Follow the settings without a restart. One PC never holds up another."""
    data["pcs"] = {}
    jobs = {}

    async def stop(names):
        ended = [jobs.pop(name)[1] for name in names]
        for job in ended:
            job.cancel()
        await asyncio.gather(*ended, return_exceptions=True)
        for name in names:
            data["pcs"].pop(name, None)

    try:
        while True:
            wanted = cfg.get("pcs")
            wanted = dict(wanted) if isinstance(wanted, dict) else {}
            await stop(
                [n for n, (pc, _) in jobs.items() if n not in wanted or wanted[n] != pc]
            )
            for name, pc in wanted.items():
                if name not in jobs:
                    job = asyncio.create_task(follow(data["pcs"], name, pc, period))
                    jobs[name] = pc, job
            await asyncio.sleep(refresh)
    finally:
        await stop(list(jobs))
