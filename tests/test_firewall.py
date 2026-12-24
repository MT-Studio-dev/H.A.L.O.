"""Check how firewall rules are read, using plain objects instead of this PC's rules."""

import subprocess
from types import SimpleNamespace

import pytest

from agent import firewall
from agent.firewall import PRIVATE, PUBLIC, TCP, UDP, fix_command, inspect, verdict

EXE = r"C:\Apps\HALO\HALO.exe"
NEEDED = [(TCP, 8765), (UDP, 5353)]


def rule(**values):
    return SimpleNamespace(
        **{
            "Enabled": True,
            "Direction": 1,
            "Profiles": PRIVATE | PUBLIC,
            "serviceName": None,
            "InterfaceTypes": "All",
            "ApplicationName": EXE.lower(),
            "RemoteAddresses": "*",
            "Protocol": firewall.ANY,
            "LocalPorts": "",
            "Action": 1,
            **values,
        }
    )


def state(*rules, active=PRIVATE):
    return verdict(rules, active, EXE, NEEDED)


def test_program_rules_from_the_windows_prompt():
    tcp, udp = rule(Protocol=TCP, LocalPorts="*"), rule(Protocol=UDP, LocalPorts="*")
    assert state(tcp, udp) == "open"
    assert state(rule(RemoteAddresses="LocalSubnet")) == "open"
    # Pressing Cancel in the prompt adds block rules, which always win.
    assert state(tcp, udp, rule(Protocol=TCP, LocalPorts="*", Action=0)) == "blocked"


def test_port_rule_alone_does_not_allow_the_local_name():
    port = rule(ApplicationName=None, Protocol=TCP, LocalPorts="80,8760-8770")
    assert state(port) == "missing"
    name = rule(ApplicationName="", Protocol=UDP, LocalPorts="5353")
    assert state(port, name) == "open"


@pytest.mark.parametrize(
    "other",
    [
        {"ApplicationName": r"C:\Old\HALO\HALO.exe"},
        {"Enabled": False},
        {"Direction": 2},
        {"Profiles": PUBLIC},
        {"serviceName": "dnscache"},
        {"InterfaceTypes": "Wireless"},
        {"RemoteAddresses": "10.0.0.5"},
        {"Protocol": 1},
        {"LocalPorts": "RPC"},
        # Store apps and sandbox accounts look like this. They say nothing about H.A.L.O.
        {"ApplicationName": None},
    ],
)
def test_unrelated_rules_neither_allow_nor_block(other):
    assert state(rule(**other)) == "missing"
    assert state(rule(), rule(**other, Action=0)) == "open"


def test_inspect_reads_this_pc_without_changing_it():
    result, public = inspect("127.0.0.1", NEEDED, r"C:\not\installed\HALO.exe")
    assert result in {"open", "missing", "shields"} and isinstance(public, bool)


def test_check_restarts_for_a_new_address_and_survives_failure(monkeypatch):
    seen = []

    def read(ip, needed):
        seen.append(ip)
        if ip == "bad":
            raise OSError("unavailable")
        return "missing", True

    monkeypatch.setattr(firewall, "inspect", read)
    check = firewall.FirewallCheck()
    for ip, expected in (("one", "missing"), ("bad", None), ("two", "missing")):
        check.poll(ip, NEEDED)
        check.worker.join(5)
        assert check.state == expected
        check.poll(ip, NEEDED)
    assert seen == ["one", "bad", "two"]


def test_copied_command_is_valid_and_narrow():
    command = fix_command(r"C:\it's here\HALO.exe")
    assert "-Profile Private" in command and "-RemoteAddress LocalSubnet" in command
    script = (
        "$errors = $null; "
        "$null = [Management.Automation.Language.Parser]::ParseInput("
        "[Console]::In.ReadToEnd(), [ref]$null, [ref]$errors); $errors.Count"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        input=command,
        capture_output=True,
        text=True,
        timeout=40,
        check=True,
    )
    assert result.stdout.strip() == "0"
    assert "$halo = 'C:\\it''s here\\HALO.exe';".replace("\\\\", "\\") in command
