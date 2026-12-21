import asyncio
import contextlib
import json

import httpx
import pytest

from agent.store import Store
from agent.workspace import watch_workspace, workspace_settings


def test_saved_services_do_not_overwrite_other_settings(tmp_path):
    store = Store(tmp_path)
    cfg = tmp_path / "config.json"
    note = json.loads(cfg.read_text())
    note["weather_name"] = "Local city"
    cfg.write_text(json.dumps(note))
    store.set_workspace(
        {"  Local  ": "http://127.0.0.1:8050/health"}, "studio/H.A.L.O."
    )
    loaded = Store(tmp_path).cfg
    assert loaded["weather_name"] == "Local city"
    assert (
        loaded["services"]
        == store.cfg["services"]
        == {"Local": "http://127.0.0.1:8050/health"}
    )
    assert loaded["github"] == "studio/H.A.L.O."
    loaded["github"] = "owner/new"
    cfg.write_text(json.dumps(loaded))
    with pytest.raises(ValueError, match="changed on disk"):
        store.set_workspace({}, "")
    assert Store(tmp_path).cfg == loaded


def test_workspace_invalid_settings(tmp_path):
    store = Store(tmp_path)
    for url in (
        "ftp://files.example",
        "relative/path",
        "http://",
        "http://a:b@host",
        "https://example.com:65536",
        "https://host/path#test",
    ):
        with pytest.raises(ValueError):
            store.set_workspace({"Local": url}, "")
    with pytest.raises(ValueError):
        workspace_settings(
            {"Test": "http://localhost", "TEST": "https://localhost"}, ""
        )
    for repo in [
        "org/..",
        "a/b/c",
        "user",
        "bad team/module",
        "https://github.com/team/repository",
    ]:
        with pytest.raises(ValueError):
            store.set_workspace({}, repo)
    assert Store(tmp_path).cfg["services"] == {}


def test_checks_isolate_failures_and_apply_live_settings():
    async def run():
        request_log = []
        waiting = asyncio.Event()
        cancelled = asyncio.Event()

        async def dispatch(request):
            request_log.append((request.url.host, request.headers.get("authorization")))
            if request.url.host == "api.github.com":
                if request.url.path.endswith("/events"):
                    return httpx.Response(
                        200, json=[{"actor": {"login": "demo"}, "type": "PushEvent"}]
                    )
                return httpx.Response(
                    200, json={"open_issues_count": 2, "stargazers_count": 4}
                )
            if request.url.host == "slow.test":
                waiting.set()
                try:
                    await asyncio.sleep(25)
                finally:
                    cancelled.set()
            if request.url.host == "offline.test":
                raise httpx.ConnectError("private-failure")
            if request.url.host == "redirect.test":
                return httpx.Response(
                    302, headers={"location": "https://redirect-target.test/"}
                )
            return httpx.Response(204)

        async def until(condition):
            for _ in range(180):
                if condition():
                    return
                await asyncio.sleep(0.01)
            pytest.fail("Service checks did not complete")

        data = {}
        cfg = {
            "github": "studio/dock",
            "github_token": "demo-value",
            "services": {
                "Online": "https://works.test/health",
                "Slow": "https://slow.test/",
                "Offline": "https://offline.test/private",
                "Redirect": "https://redirect.test/",
            },
        }
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(dispatch), follow_redirects=True
        ) as client:
            task = asyncio.create_task(watch_workspace(cfg, data, client, refresh=0.01))
            try:
                await until(
                    lambda: (
                        waiting.is_set()
                        and data.get("github")
                        and len(data.get("services", {})) == 3
                    )
                )
                assert data["services"]["Offline"] is None
                assert data["services"]["Online"]["code"] == 204
                assert data["services"]["Redirect"]["code"] == 302
                assert data["github"]["events"] == ["demo · Push"]
                assert all(host != "redirect-target.test" for host, _ in request_log)
                assert all(
                    header
                    == ("Bearer demo-value" if host == "api.github.com" else None)
                    for host, header in request_log
                )
                assert not any(
                    word in json.dumps(data)
                    for word in ["demo-value", "private", ".test"]
                )
                cfg.update(services={"Kitna": "http://new.test/status"}, github="")
                await until(lambda: "Kitna" in data["services"])
                assert cancelled.is_set()
                assert list(data["services"]) == ["Kitna"] and "github" not in data
                cfg.update(services={})
                await until(lambda: not data["services"])
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    asyncio.run(run())


def test_kitna_status_is_bounded_private_and_recovers():
    async def run():
        checks = [
            {"status": "degraded", "detail": "local-secret"},
            {"ok": False},
            {"status": "custom secret"},
            {"ok": True, "data": "x" * 17000},
            {"healthy": True},
        ]
        count = 0

        def serve(request):
            nonlocal count
            count += 1
            return httpx.Response(200, json=checks[min(count, len(checks)) - 1])

        data = {}
        cfg = {"services": {"Kitna API": "http://local/secret-path"}}
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as http:
            task = asyncio.create_task(
                watch_workspace(cfg, data, http, refresh=0.005, check_period=0.005)
            )
            try:
                async with asyncio.timeout(3):
                    while count < 6:
                        await asyncio.sleep(0.002)
                    assert data["serviceHistory"]["Kitna API"][:5] == [
                        "warn",
                        "down",
                        "warn",
                        "warn",
                        "up",
                    ]
                    assert data["services"]["Kitna API"]["status"] == "Healthy"
                    assert "secret" not in str(data)
                    while count < 26:
                        await asyncio.sleep(0.01)
                    assert data["serviceHistory"]["Kitna API"] == ["up"] * 20
                    cfg["services"] = {}
                    while data["serviceHistory"]:
                        await asyncio.sleep(0.01)
                    assert data["services"] == {}
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    asyncio.run(run())
