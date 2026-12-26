"""Entry point of HALO.exe."""

import os
import sys
from pathlib import Path


def check():
    """Smoke-test the installed runtime without using the user's data or network."""
    import json
    import logging
    import tempfile
    import traceback

    import httpx

    report = Path.cwd() / "halo-check.json"
    try:
        with tempfile.TemporaryDirectory() as folder:
            os.environ["HALO_DATA"] = folder
            from agent import VERSION
            from agent.desktop import Panel, tk
            from agent.discovery import network_keys, phone_name
            from agent.host import certificates
            from agent.windows import outputs

            root = tk.Tk()
            root.withdraw()
            panel = Panel(root)
            results = {}

            def examine(patience=30):
                live = panel.server and panel.server.config.app.state.live
                if live and not live.stamp and patience:
                    # The first start takes longer while Windows scans the new file.
                    root.after(1000, examine, patience - 1)
                    return
                try:
                    if not panel.server.started or not panel.thread.is_alive():
                        raise RuntimeError(
                            "Test agent could not start on 127.0.0.1:8765"
                        )
                    with httpx.Client(
                        base_url=panel.url,
                        trust_env=False,
                        timeout=4,
                        headers={"origin": panel.url, "X-Halo": "dock"},
                    ) as client:
                        results["page"] = client.get("/").status_code
                        results["protected"] = (
                            client.get("/api/v1/connection").status_code == 401
                        )
                        for grant in panel.grants.values():
                            grant.set(False)
                        panel.pairbtn.invoke()
                        if not panel.store.pending:
                            raise RuntimeError("New pairing code button is unavailable")
                        client.post(
                            "/api/v1/pair",
                            json={
                                "code": panel.store.pending[0],
                                "name": "Temporary display",
                            },
                        ).raise_for_status()
                        connection = (
                            client.get("/api/v1/connection").raise_for_status().json()
                        )
                        results["version"] = VERSION
                        results["paired"] = (
                            connection["version"] == VERSION
                            and connection["sampleAgeMs"] is not None
                        )
                        panel.tick()
                        panel.devices.selection_set(0)
                        editor = panel.edit_permissions()
                        editor.grants["integrations"].set(True)
                        editor.save_button.invoke()
                        changed = client.get("/api/v1/status").raise_for_status().json()
                        results["permissions"] = changed["device"]["grants"] == [
                            "integrations"
                        ]
                        summary = client.get("/api/v1/summary").raise_for_status()
                        panel.show_pcs()
                        panel.pc_window.withdraw()
                        results["pcs"] = (
                            summary.json()["ram"] > 0
                            and panel.pc_window.winfo_exists() == 1
                        )
                        client.post("/api/v1/forget", json={}).raise_for_status()
                        results["revoked"] = not panel.store.devices()
                    from agent.desktop import ServiceEditor

                    services = ServiceEditor(panel)
                    services.withdraw()
                    services.name.insert(0, "Local test")
                    services.url.insert(0, "http://127.0.0.1:8765/")
                    from datetime import date

                    from agent.agenda import read_agenda

                    calendar = Path(folder) / "demo.ics"
                    calendar.write_text(
                        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nUID:one\n"
                        "DTSTART;TZID=Asia/Kolkata:20261111T170000\n"
                        "RRULE:FREQ=DAILY;COUNT=2\nSUMMARY:Test\nEND:VEVENT\nEND:VCALENDAR\n"
                    )
                    from agent.devices import Broker, Home

                    services.set_calendar(str(calendar))
                    services.broker.enabled.set(True)
                    services.broker.address.insert(0, "127.0.0.1")
                    services.broker.items.delete("1.0", "end")
                    services.broker.items.insert(
                        "1.0", '{"Room":{"topic":"desk/temp","field":"t"}}'
                    )
                    services.save(notify_restart=False)
                    demo = Broker(panel.store.cfg["mqtt"])
                    demo.state("Connected")
                    demo.receive("desk/temp", b'{"t":22}')
                    results["devices"] = demo.snapshot()["sensors"]["Room"][
                        "value"
                    ] == "22" and Home(
                        {
                            "url": "http://127.0.0.1",
                            "token": "fixture",
                            "entities": {"Lamp": "light.desk"},
                        }
                    ).controls() == ["Lamp"]
                    entries = read_agenda(
                        panel.store.cfg["calendar_file"], today=date(2026, 11, 10)
                    )["events"]
                    results["agenda"] = len(entries) == 2 and all(
                        row["title"] == "Busy" for row in entries
                    )
                    results["services"] = panel.store.cfg["services"] == {
                        "Local test": "http://127.0.0.1:8765/"
                    }
                    panel.store.set_workspace({}, "")
                    panel.show_sensors()
                    panel.sensor_panel.withdraw()
                    name = phone_name(Path(folder))
                    from zeroconf import AddressResolverIPv4, Zeroconf

                    from agent.discovery import PhoneServer

                    # Look the link up as a phone would, but only inside this PC.
                    link = PhoneServer(panel.server.config, name)
                    link.announce()
                    with Zeroconf(interfaces=["127.0.0.1"]) as phone:
                        results["lookup"] = AddressResolverIPv4(name + ".").request(
                            phone, 3000
                        )
                    link.discovery.close()
                    first = certificates(Path(folder), name)[0].read_bytes()
                    from agent.firewall import MDNS, TCP, UDP, inspect
                    from agent.host import PORT, addresses

                    results["firewall"] = all(
                        inspect(ip, [(TCP, PORT), (UDP, MDNS)])
                        for ip in addresses().values()
                    )
                    results.update(
                        stable=name == phone_name(Path(folder))
                        and first == certificates(Path(folder), name)[0].read_bytes()
                        and isinstance(network_keys(), dict),
                        sensors=bool(panel.sensor_panel.winfo_exists()),
                        started=panel.server.started,
                        telemetry=bool(live.values),
                        frameView=live.frameview.status,
                        cpuTemperature=live.values.get("cpuTemp") is not None,
                        cpuClock=live.values.get("cpuClock"),
                        fanSpeed=live.values.get("fanRpm") is not None,
                        sound=bool(live.audio),
                        gpu=live.values.get("gpu") is not None,
                        outputs=len(outputs()),
                        ca=certificates(Path(folder), "192.168.1.50")[0].is_file(),
                    )
                except Exception as exc:
                    logging.getLogger(__name__).debug("Self-test failed", exc_info=True)
                    results["failure"] = type(exc).__name__
                    results["error"] = traceback.format_exc()
                finally:
                    panel.quit()

            root.after(7000, examine)
            root.mainloop()
            report.write_text(json.dumps(results), encoding="utf-8")
    except Exception:
        report.write_text(traceback.format_exc(), encoding="utf-8")
        raise


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        import argparse

        parser = argparse.ArgumentParser()
        parser.add_argument(
            "--ip", help="Bind to one existing private or VPN interface"
        )
        parser.add_argument(
            "--adapter", help="Require this adapter for the selected IP"
        )
        parser.add_argument(
            "--tray", action="store_true", help="Start without opening the window"
        )
        parser.add_argument(
            "--quit",
            action="store_true",
            help="End the running copy, for example before an update",
        )
        args = parser.parse_args()
        if args.quit:
            from agent.instance import end_running
            from agent.store import DATA

            sys.exit(0 if end_running(DATA) else 1)

        from agent.desktop import main

        main(args.ip, args.adapter, args.tray)
