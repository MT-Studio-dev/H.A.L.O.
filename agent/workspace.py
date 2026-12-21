"""Read-only health checks configured on the Windows PC."""

import asyncio
import json
import re
import time
from urllib.parse import quote, urlsplit


def workspace_settings(services, repo):
    clean = {}
    for name, url in services.items():
        label = name.strip()
        address = url.strip()
        if not 1 <= len(label) <= 52 or not label.isprintable():
            raise ValueError("Give the service a name of up to 52 characters.")
        if label.casefold() in {key.casefold() for key in clean}:
            raise ValueError("Use a different name for each service.")
        try:
            parsed = urlsplit(address)
            valid = (
                parsed.scheme in ("http", "https")
                and parsed.hostname
                and parsed.port != 0
                and parsed.username is None
                and not parsed.fragment
                and "\\" not in address
                and not any(c.isspace() for c in address)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(
                "Give this service a full HTTP or HTTPS address without a login or fragment."
            )
        clean[label] = address
    repo = repo.strip()
    if repo and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}", repo
    ):
        raise ValueError("Use owner/repository for GitHub or leave it blank.")
    return {"services": clean, "github": repo}


async def repository(client, repo, token):
    headers = {"Authorization": "Bearer " + token} if token else {}
    base = "https://api.github.com/repos/" + quote(repo, safe="/")
    project = (await client.get(base, headers=headers)).raise_for_status().json()
    events = (
        (await client.get(base + "/events?per_page=4", headers=headers))
        .raise_for_status()
        .json()
    )
    return {
        "name": repo,
        "issues": project["open_issues_count"],
        "stars": project["stargazers_count"],
        "events": [
            e["actor"]["login"] + " · " + e["type"].removesuffix("Event")
            for e in events[:4]
        ],
    }


async def kitna_status(response):
    """Optional JSON on a named Kitna health route. Only return fixed labels."""
    if (
        response.status_code != 200
        or "json" not in response.headers.get("content-type", "").lower()
    ):
        return None
    body = bytearray()
    async for chunk in response.aiter_bytes(chunk_size=4096):
        if len(body) + len(chunk) > 16384:
            return "Unknown"
        body.extend(chunk)
    try:
        value = json.loads(body)
    except (ValueError, RecursionError):
        return "Unknown"
    if isinstance(value, dict):
        state = value.get("status", value.get("healthy", value.get("ok")))
        if state is True or str(state).lower() in (
            "ok",
            "up",
            "healthy",
            "online",
            "operational",
        ):
            return "Healthy"
        if state is False or str(state).lower() in (
            "down",
            "error",
            "offline",
            "unhealthy",
            "failed",
        ):
            return "Unhealthy"
        if str(state).lower() in ("degraded", "warning", "partial"):
            return "Degraded"
    return "Unknown"


async def health(client, url, kitna=False):
    start = time.monotonic()
    async with client.stream("GET", url, follow_redirects=False) as response:
        result = {
            "ms": round((time.monotonic() - start) * 1000),
            "code": response.status_code,
        }
        if kitna:
            status = await kitna_status(response)
            if status:
                result["status"] = status
        return result


async def watch_workspace(cfg, data, http, refresh=1, check_period=15):
    """Run independent checks. Drop old results and jobs on a PC settings change."""
    active = None
    jobs = []

    async def poll(target, key, period, fetch, *args):
        while True:
            try:
                target[key] = await asyncio.wait_for(fetch(http, *args), timeout=6)
            except Exception:  # noqa: BLE001 - never publish an error, URL or token to a phone
                target[key] = None
            if fetch is health:
                value = target[key]
                state = (
                    "down"
                    if not value
                    or value["code"] >= 400
                    or value.get("status") == "Unhealthy"
                    else "warn"
                    if value["code"] >= 300
                    or value.get("status") in ("Degraded", "Unknown")
                    else "up"
                )
                history = data["serviceHistory"].setdefault(key, [])
                history.append(state)
                del history[:-20]
            await asyncio.sleep(period)

    async def stop():
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        jobs.clear()

    try:
        while True:
            services = cfg.get("services") or {}
            if not isinstance(services, dict):
                services = {}
            repo = cfg.get("github") or ""
            requested = (services, repo)
            if requested != active:
                await stop()
                active = requested
                data["services"] = {}
                data["serviceHistory"] = {}
                data.pop("github", None)
                for name, url in services.items():
                    jobs.append(
                        asyncio.create_task(
                            poll(
                                data["services"],
                                name,
                                check_period,
                                health,
                                url,
                                name.casefold() in ("kitna", "kitna api"),
                            )
                        )
                    )
                if repo:
                    jobs.append(
                        asyncio.create_task(
                            poll(
                                data,
                                "github",
                                300,
                                repository,
                                repo,
                                cfg.get("github_token"),
                            )
                        )
                    )
            await asyncio.sleep(refresh)
    finally:
        await stop()
