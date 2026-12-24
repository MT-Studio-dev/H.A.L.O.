"""An opt-in read-only agenda. Never open links or attachments from calendar files."""

import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path

LIMIT = 2 * 1024 * 1024
DAYS = 14


def calendar_file(value):
    if not value:
        return ""
    path = Path(value)
    if (
        not path.is_absolute()
        or path.drive.startswith("\\")
        or path.suffix.lower() != ".ics"
        or not path.is_file()
        or path.stat().st_size > LIMIT
    ):
        raise ValueError("Select a local .ics calendar file up to 2 MiB.")
    return str(path)


# Expansion needs these. A mistake anywhere else, such as in a map position, is harmless.
SCHEDULE = {
    "DTSTART",
    "DTEND",
    "DURATION",
    "EXDATE",
    "RDATE",
    "RECURRENCE-ID",
    "RRULE",
    "SEQUENCE",
}


def supported(event):
    """This is a desk agenda. Reject dense or broken entries before expansion."""
    try:
        if any(str(name).upper() in SCHEDULE for name, _ in event.errors):
            return False
        _ = event.start, event.end
        rule = event.get("RRULE")
        return not rule or (
            str(rule["FREQ"][0]).upper() in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
            # An interval of zero never moves forward, so expanding it never ends.
            and all(step > 0 for step in rule.get("INTERVAL", []))
            and all(
                len(rule.get(k, [])) < 2 for k in ("BYHOUR", "BYMINUTE", "BYSECOND")
            )
        )
    except (ValueError, LookupError, TypeError, AttributeError):
        return False


def read_agenda(filename, titles=False, today=None):
    import recurring_ical_events
    from icalendar import Calendar

    today = today or date.today()
    end = today + timedelta(days=DAYS)
    with Path(calendar_file(filename)).open("rb") as file:
        source = file.read(LIMIT + 1)
    if len(source) > LIMIT:
        raise ValueError("Calendar too large")
    calendar = Calendar.from_ical(source)
    if calendar.name != "VCALENDAR":
        raise ValueError("Select a calendar")
    events = calendar.walk("VEVENT")
    if len(events) > 2000:
        raise ValueError("Too many calendar entries")
    # Leave out an entry we cannot read, and count it, instead of hiding every other one.
    skipped = {id(item) for item in events if not supported(item)}
    calendar.subcomponents = [
        item for item in calendar.subcomponents if id(item) not in skipped
    ]
    rows = []
    # Include the adjacent UTC dates for events crossing local midnight.
    for event in recurring_ical_events.of(calendar).between(
        today - timedelta(days=1), end + timedelta(days=1)
    ):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start, finish = event.start, event.end
        all_day = not isinstance(start, datetime)
        if all_day:
            first, last = start, max(start, finish - timedelta(days=1))
        else:
            start = start.astimezone()
            finish = finish.astimezone()
            first = start.date()
            last = max(first, (finish - timedelta(microseconds=1)).date())
        if last < today or first >= end:
            continue
        title = "Busy"
        if titles and str(event.get("CLASS", "PUBLIC")).upper() == "PUBLIC":
            title = " ".join(str(event.get("SUMMARY", "")).split())[:96] or "Busy"
        rows.append(
            {
                "title": title,
                "allDay": all_day,
                "start": start.isoformat(),
                "end": finish.isoformat(),
            }
        )
    rows.sort(key=lambda r: r["start"])
    return {
        "events": rows[:50],
        "more": len(rows) > 50,
        "skipped": len(skipped),
        "until": (end - timedelta(days=1)).isoformat(),
    }


async def watch_agenda(cfg, data, interval=1):
    """Single background read at a time. Drop a late result after a settings change."""
    last = None
    deadline = 0
    loop = asyncio.get_running_loop()

    def selected():
        return cfg.get("calendar_file"), cfg.get("calendar_titles") is True

    while True:
        settings = selected()
        if settings != last or loop.time() >= deadline:
            if settings != last:
                data.pop("agenda", None)
            last = settings
            if settings[0]:
                try:
                    agenda = await asyncio.to_thread(read_agenda, *settings)
                except Exception:  # noqa: BLE001 - a calendar failure stays local
                    agenda = None
                if settings == selected():
                    data["agenda"] = agenda
            deadline = loop.time() + 60
        await asyncio.sleep(interval)
