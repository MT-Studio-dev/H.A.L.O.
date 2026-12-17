"""Entry point for the portable Windows executable."""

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
            from agent.host import certificates
            from agent.windows import outputs

            root = tk.Tk()
            root.withdraw()
            panel = Panel(root)
            results = {}

            def inspect():
                try:
                    live = panel.server.config.app.state.live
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
                        client.post(
                            "/api/v1/pair",
                            json={
                                "code": panel.store.issue([]),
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
                        client.post("/api/v1/forget", json={}).raise_for_status()
                        results["revoked"] = not panel.store.devices()
                    results.update(
                        started=panel.server.started,
                        telemetry=bool(live.values),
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

            root.after(7000, inspect)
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

        from agent.desktop import main

        parser = argparse.ArgumentParser()
        parser.add_argument(
            "--ip", help="Bind to one existing private or VPN interface"
        )
        parser.add_argument(
            "--adapter", help="Require this adapter for the selected IP"
        )
        args = parser.parse_args()
        main(args.ip, args.adapter)
