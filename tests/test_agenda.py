import asyncio
import contextlib
from datetime import date, datetime

import pytest

from agent.agenda import LIMIT, read_agenda, watch_agenda
from agent.store import Store


def calendar(tmp_path):
    path = tmp_path / "example.ics"
    path.write_text("""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Studio//Dock//EN
BEGIN:VEVENT
UID:focus
DTSTART:20261102T100000
DTEND:20261102T110000
RRULE:FREQ=DAILY;COUNT=4
EXDATE:20261103T100000
SUMMARY:Focus time
DESCRIPTION:Sensitive agenda
LOCATION:Secret room
URL:https://secret.test
END:VEVENT
BEGIN:VEVENT
UID:private
DTSTART;VALUE=DATE:20261101
DTEND;VALUE=DATE:20261104
CLASS:PRIVATE
SUMMARY:Secret trip
END:VEVENT
BEGIN:VEVENT
UID:cancel
DTSTART:20261104T110000Z
SUMMARY:Cancelled event
STATUS:CANCELLED
END:VEVENT
BEGIN:VEVENT
UID:away
DTSTART;TZID=Asia/Kolkata:20261108T191000
DTEND;TZID=Asia/Kolkata:20261108T194000
SUMMARY:Call
END:VEVENT
END:VCALENDAR
""")
    return path


def test_recurring_agenda_privacy_time_zones_and_exceptions(tmp_path):
    path = calendar(tmp_path)
    now = date(2026, 11, 2)
    result = read_agenda(path, today=now)
    assert {item["title"] for item in result["events"]} == {"Busy"}
    view = read_agenda(path, True, now)
    assert view["until"] == "2026-11-15" and not view["more"]
    assert [r["title"] for r in view["events"]] == [
        "Busy",
        "Focus time",
        "Focus time",
        "Focus time",
        "Call",
    ]
    assert view["events"][0]["allDay"] and view["events"][0]["end"] == "2026-11-04"
    assert view["events"][2]["start"].startswith("2026-11-04")
    assert datetime.fromisoformat(
        view["events"][-1]["start"]
    ) == datetime.fromisoformat("2026-11-08T13:40:00+00:00")
    assert not any(
        x in str(view).lower() for x in ["secret", "sensitive", ".ics", "2026-11-03"]
    )


def test_calendar_setting_and_bounds(tmp_path):
    store = Store(tmp_path)
    path = calendar(tmp_path)
    store.set_workspace({}, "", str(path), True)
    assert Store(tmp_path).cfg["calendar_file"] == str(path)
    for bad in [
        str(tmp_path / "config.json"),
        "relative.ics",
        r"\\example\share\today.ics",
    ]:
        with pytest.raises(ValueError):
            store.set_workspace({}, "", bad)
    path.write_text(path.read_text().replace("DAILY", "SECONDLY"))
    dense = read_agenda(path, True, date(2026, 11, 2))
    assert [r["title"] for r in dense["events"]] == ["Busy", "Call"]
    assert dense["skipped"] == 1
    path.write_bytes(b"x" * (LIMIT + 1))
    with pytest.raises(ValueError):
        store.set_workspace({}, "", str(path))
    store.set_workspace({}, "", "", True)
    assert not store.cfg["calendar_file"] and not store.cfg["calendar_titles"]


@pytest.mark.parametrize(
    "bad",
    [
        "SUMMARY:No start",
        "DTSTART:garbage",
        "DTSTART:20261102T080000\nRRULE:FREQ=HOURLY;COUNT=3",
        "DTSTART:20261102T080000\nRRULE:COUNT=3",
        "DTSTART:20261102T080000\nRRULE:FREQ=DAILY;COUNT=2\nRRULE:FREQ=WEEKLY;COUNT=2",
        "DTSTART;VALUE=DATE:20261102\nDTEND:20261102T090000",
        "DTSTART:20261102T080000\nRRULE:FREQ=DAILY;INTERVAL=0",
        "DTSTART:20261102T080000\nRDATE:garbage",
        "DTSTART:20261102T080000\nRRULE:FREQ=DAILY;COUNT=2\nEXDATE:garbage",
        "DTSTART:20261102T080000\nRECURRENCE-ID:garbage",
        "DTSTART:20261102T080000\nSEQUENCE:garbage",
    ],
)
def test_one_bad_entry_does_not_hide_the_calendar(tmp_path, bad):
    path = calendar(tmp_path)
    now = date(2026, 11, 2)
    expected = read_agenda(path, True, now)
    assert expected["skipped"] == 0
    entry = f"BEGIN:VEVENT\nUID:bad\n{bad}\nEND:VEVENT\n"
    path.write_text(path.read_text().replace("END:VCALENDAR", entry + "END:VCALENDAR"))
    assert read_agenda(path, True, now) == {**expected, "skipped": 1}


def test_live_agenda_failure_change_and_removal(tmp_path):
    async def run():
        cfg = {"calendar_file": str(tmp_path / "missing.ics")}
        data = {}

        async def until(f):
            for _ in range(150):
                if f():
                    return
                await asyncio.sleep(0.02)
            pytest.fail("Agenda did not refresh")

        task = asyncio.create_task(watch_agenda(cfg, data, interval=0.01))
        try:
            await until(lambda: "agenda" in data)
            assert data["agenda"] is None
            cfg["calendar_file"] = str(calendar(tmp_path))
            await until(lambda: data.get("agenda"))
            cfg["calendar_file"] = ""
            await until(lambda: "agenda" not in data)
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    asyncio.run(run())
