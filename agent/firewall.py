"""Read Windows Firewall to explain an unreachable dock. The user can allow this program."""

import logging
import ntpath
import os
import re
import subprocess
import threading
import time
import uuid
from ctypes import HRESULT, POINTER, c_int
from pathlib import Path

import psutil
import win32api
from comtypes import COMMETHOD, GUID, COMError, IUnknown
from win32com.shell import shell

from .discovery import network_keys

# In a virtual environment, sys.executable only starts the program that receives the data.
PROGRAM = psutil.Process().exe()

log = logging.getLogger(__name__)
TCP, UDP, ANY = 6, 17, 256
MDNS = 5353
PRIVATE, PUBLIC = 2, 4
RETRY, RELAXED = 5, 30


class INetwork(IUnknown):
    _iid_ = GUID("{DCB00002-570F-4A9B-8D69-199FDBA5723B}")


class INetworkListManager(IUnknown):
    _iid_ = GUID("{DCB00000-570F-4A9B-8D69-199FDBA5723B}")


def slots(*names):
    # Only the order matters for methods that are never called.
    return [COMMETHOD([], HRESULT, name) for name in names]


DISPATCH = ("GetTypeInfoCount", "GetTypeInfo", "GetIDsOfNames", "Invoke")
INetwork._methods_ = [
    *slots(
        *DISPATCH,
        "GetName",
        "SetName",
        "GetDescription",
        "SetDescription",
        "GetNetworkId",
        "GetDomainType",
        "GetNetworkConnections",
        "GetTimeCreatedAndConnected",
        "IsConnectedToInternet",
        "IsConnected",
        "GetConnectivity",
    ),
    COMMETHOD([], HRESULT, "GetCategory", (["out"], POINTER(c_int), "category")),
]
INetworkListManager._methods_ = [
    *slots(*DISPATCH, "GetNetworks"),
    COMMETHOD(
        [],
        HRESULT,
        "GetNetwork",
        (["in"], GUID, "network"),
        (["out"], POINTER(POINTER(INetwork)), "result"),
    ),
]


def profile(network):
    """The firewall profile of one Windows network. Several can be active at once."""
    from comtypes import CoCreateInstance

    manager = CoCreateInstance(
        GUID("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}"), INetworkListManager
    )
    category = manager.GetNetwork(
        GUID("{" + str(uuid.UUID(network)) + "}")
    ).GetCategory()
    return {0: PUBLIC, 1: PRIVATE, 2: 1}[category]


def program_path(value):
    return ntpath.normcase(ntpath.normpath(os.path.expandvars(value)))


def has_port(ports, port):
    for part in str(ports or "").split(","):
        first, _, last = part.strip().partition("-")
        if first.isdigit() and int(first) <= port <= int(
            last if last.isdigit() else first
        ):
            return True
    return False


def verdict(rules, active, program, needed):
    """Match how Windows decides: any block wins, then every need must be allowed."""
    program = program_path(program)
    allowed = set()
    for rule in rules:
        if not (rule.Enabled and rule.Direction == 1 and rule.Profiles & active):
            continue
        if rule.serviceName or rule.InterfaceTypes not in ("All", None, ""):
            continue
        named = rule.ApplicationName
        if named and program_path(named) != program:
            continue
        remote = str(rule.RemoteAddresses or "*").casefold().split(",")
        if "*" not in remote and "localsubnet" not in remote:
            continue
        for protocol, port in needed:
            if rule.Protocol not in (protocol, ANY):
                continue
            everything = rule.LocalPorts in (None, "", "*")
            # A rule for every program and port belongs to a Store app or another user.
            # This interface does not say which, so it proves nothing about H.A.L.O.
            if not has_port(rule.LocalPorts, port) and not (everything and named):
                continue
            if rule.Action == 0:
                return "blocked"
            allowed.add((protocol, port))
    return "open" if allowed >= set(needed) else "missing"


def inspect(ip, needed, program=PROGRAM):
    """What Windows Firewall does with a phone that wants to reach this address."""
    from win32com.client import dynamic

    policy = dynamic.Dispatch("HNetCfg.FwPolicy2")
    active = policy.CurrentProfileTypes
    key = network_keys().get(ip)
    if key:
        try:
            active = profile(key.split(":")[1])
        except (COMError, OSError, KeyError, ValueError):
            log.debug("Network category unavailable", exc_info=True)
    on = [n for n in (1, PRIVATE, PUBLIC) if active & n and policy.FirewallEnabled(n)]
    if not on:
        return "open"
    if any(policy.BlockAllInboundTraffic(n) for n in on):
        return "shields"
    return verdict(policy.Rules, sum(on), program, needed)


def fix_command(program=PROGRAM):
    """Allow one program, and only for devices in the same local network.

    The kind of network does not matter. Windows 11 calls every new network Public, also the
    one at home, and H.A.L.O. only listens on networks that the user confirmed.
    """
    # PowerShell also reads typographic single quotes as quotes.
    path = re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", program)
    return (
        f"$halo = '{path}'; "
        "Get-NetFirewallApplicationFilter | Where-Object Program -eq $halo | "
        "Get-NetFirewallRule | Where-Object Direction -eq Inbound | Remove-NetFirewallRule; "
        "New-NetFirewallRule -DisplayName 'H.A.L.O.' -Direction Inbound -Action Allow "
        "-Program $halo -Profile Any -RemoteAddress LocalSubnet"
    )


def allow(program=PROGRAM):
    """Run that command once as administrator. Windows asks the user first."""
    tool = Path(win32api.GetSystemDirectory()) / "WindowsPowerShell/v1.0/powershell.exe"
    # Otherwise PowerShell first looks for its modules in Documents, where every program can write.
    own = "$env:PSModulePath = $PSHOME + '\\Modules'; "
    words = ["-NoProfile", "-NonInteractive", "-Command", own + fix_command(program)]
    shell.ShellExecuteEx(
        lpVerb="runas",
        lpFile=str(tool),
        lpParameters=subprocess.list2cmdline(words),
        nShow=0,
    )


class FirewallCheck:
    """Repeat the check away from the UI thread, so a fix shows up on its own."""

    def __init__(self):
        self.state = None
        self.worker = None
        self.target = None
        self.due = 0

    def poll(self, ip, needed):
        target = (ip, tuple(needed))
        if target != self.target:
            self.target, self.state, self.due = target, None, 0
        if time.monotonic() < self.due or (self.worker and self.worker.is_alive()):
            return
        self.due = time.monotonic() + RETRY
        self.worker = threading.Thread(target=self.run, args=target, daemon=True)
        self.worker.start()

    def run(self, ip, needed):
        import pythoncom

        pythoncom.CoInitialize()
        try:
            state = inspect(ip, needed)
        except Exception:
            # Diagnosis is optional. Never let it affect the connection itself.
            log.debug("Firewall check unavailable", exc_info=True)
            state = None
        finally:
            pythoncom.CoUninitialize()
        if (ip, needed) == self.target:
            self.state = state
            if state in ("open", None):
                self.due = time.monotonic() + RELAXED
