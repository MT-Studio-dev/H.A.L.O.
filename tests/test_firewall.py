"""Check how firewall rules are read, using plain objects instead of this PC's rules."""

import base64
import subprocess
from types import SimpleNamespace

import psutil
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


@pytest.mark.parametrize("active", [1, PRIVATE, PUBLIC])
def test_the_rule_of_the_command_works_on_every_kind_of_network(active):
    own = rule(Profiles=0x7FFFFFFF, RemoteAddresses="LocalSubnet", LocalPorts="*")
    assert state(own, active=active) == "open"
    # Windows adds these itself as soon as it asks, and they stay after Cancel.
    asked = [rule(Profiles=active, Protocol=p, Action=0) for p in (TCP, UDP)]
    assert state(*asked, active=active) == "blocked"


def test_the_rule_names_the_program_that_windows_sees():
    assert psutil.Process().exe() in fix_command()


def test_windows_asks_before_the_command_runs(monkeypatch):
    runs = []
    monkeypatch.setattr(
        firewall.shell, "ShellExecuteEx", lambda **how: runs.append(how)
    )
    firewall.allow(EXE)
    assert len(runs) == 1 and runs[0]["lpVerb"] == "runas"
    assert runs[0]["lpFile"].lower().endswith(r"\powershell.exe")
    assert fix_command(EXE) in runs[0]["lpParameters"]


def test_inspect_reads_this_pc_without_changing_it():
    result = inspect("127.0.0.1", NEEDED, r"C:\not\installed\HALO.exe")
    assert result in {"open", "missing", "shields"}


def test_check_restarts_for_a_new_address_and_survives_failure(monkeypatch):
    seen = []

    def read(ip, needed):
        seen.append(ip)
        if ip == "bad":
            raise OSError("unavailable")
        return "missing"

    monkeypatch.setattr(firewall, "inspect", read)
    check = firewall.FirewallCheck()
    for ip, expected in (("one", "missing"), ("bad", None), ("two", "missing")):
        check.poll(ip, NEEDED)
        check.worker.join(5)
        assert check.state == expected
        check.poll(ip, NEEDED)
    assert seen == ["one", "bad", "two"]


@pytest.mark.parametrize(
    "program", [r"C:\it's here\HALO.exe", "C:\\Anna\u2019s apps\\HALO [1]\\HALO.exe"]
)
def test_copied_command_is_valid_and_narrow(tmp_path, program):
    command = fix_command(program)
    # Windows calls most home networks Public. The local subnet keeps the rule narrow.
    assert "-Profile Any" in command and "-RemoteAddress LocalSubnet" in command
    # Only parse it. Running it would change this PC's firewall.
    file = tmp_path / "command.ps1"
    file.write_text(command, encoding="utf-8-sig")
    script = (
        "$tokens = $errors = $null; "
        "$parsed = [Management.Automation.Language.Parser]::ParseFile("
        f"'{file}', [ref]$tokens, [ref]$errors); "
        "$path = $parsed.EndBlock.Statements[0].Right.Expression.Value; "
        "$bytes = [Text.Encoding]::UTF8.GetBytes($path); "
        '"$($errors.Count) $([Convert]::ToBase64String($bytes))"'
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        timeout=40,
        check=True,
    )
    errors, path = result.stdout.split()
    assert errors == "0" and base64.b64decode(path).decode() == program
