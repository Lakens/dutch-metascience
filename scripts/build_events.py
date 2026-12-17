"""Events page and calendar file.

Usage: python -I build_events.py <events.json> <docs folder of the website>
Output: <docs>/data/events.json (read by events.html) and <docs>/events.ics (the calendar people subscribe to).
The page shows every event. The calendar file holds only the events from CALENDAR_FROM on, so that subscribers do not get
years of past events; an event that was once in the calendar stays in it after it has passed.

events.json is a hand-made list. Fields of an event:
  id         never change it: calendar programs use it to recognise an event whose date or text changed
  title, place, url (the organiser's page), where ("nl", "online" or "abroad")
  start, end (YYYY-MM-DD; leave end out for one day)
  start_time, end_time (HH:MM, time in the Netherlands; only for events of one day; leave both out for whole days)
  organiser, note, deadlines ([{"date", "what"}]) (optional)
  checked    the day the details were last compared with the organiser's page
The script stops, and writes nothing, when an event has a missing, unknown or impossible value.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REQUIRED = {"id", "title", "start", "place", "where", "url", "checked"}
OPTIONAL = {"end", "start_time", "end_time", "organiser", "note", "deadlines"}
TZ = ZoneInfo("Europe/Amsterdam")
CALENDAR_FROM = "2027-01-01"


def check(events):
    seen = set()
    for e in events:
        name = e.get("id", e)
        missing, unknown = REQUIRED - e.keys(), e.keys() - REQUIRED - OPTIONAL
        if missing or unknown:
            sys.exit(f"{name}: missing {sorted(missing)}, unknown {sorted(unknown)}")
        if e["id"] in seen:
            sys.exit(f"{name}: id used twice")
        seen.add(e["id"])
        if e["where"] not in ("nl", "online", "abroad"):
            sys.exit(f"{name}: where must be nl, online or abroad")
        if not e["url"].startswith("https://"):
            sys.exit(f"{name}: url must start with https://")
        e.setdefault("end", e["start"])
        date.fromisoformat(e["checked"])
        if date.fromisoformat(e["end"]) < date.fromisoformat(e["start"]):
            sys.exit(f"{name}: ends before it starts")
        if ("start_time" in e) != ("end_time" in e):
            sys.exit(f"{name}: give both start_time and end_time, or neither")
        if "start_time" in e:
            if e["end"] != e["start"]:
                sys.exit(f"{name}: times are only possible for events of one day")
            if moment(e["start"], e["end_time"]) <= moment(e["start"], e["start_time"]):
                sys.exit(f"{name}: ends before it starts")
        for d in e.get("deadlines", []):
            if date.fromisoformat(d["date"]) > date.fromisoformat(e["end"]) or not d["what"]:
                sys.exit(f"{name}: deadline after the event, or without a description")


def moment(day, time):
    return datetime.fromisoformat(f"{day}T{time}").replace(tzinfo=TZ)


def text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """The calendar format allows 75 bytes per line; longer lines continue after a line break and a space."""
    parts, cur, limit = [], "", 75
    for ch in line:
        if len((cur + ch).encode()) > limit:
            parts.append(cur)
            cur, limit = "", 74
        cur += ch
    return "\r\n ".join(parts + [cur])


def ics(events):
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Dutch Metascience//Events//EN", "CALSCALE:GREGORIAN",
           "METHOD:PUBLISH", "X-WR-CALNAME:Metascience events", "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D"]
    for e in events:
        out += ["BEGIN:VEVENT", f"UID:{e['id']}@dutch-metascience",
                f"DTSTAMP:{e['checked'].replace('-', '')}T000000Z"]
        if "start_time" in e:
            for key, t in (("DTSTART", "start_time"), ("DTEND", "end_time")):
                out.append(f"{key}:{moment(e['start'], e[t]).astimezone(timezone.utc):%Y%m%dT%H%M%SZ}")
        else:   # the end of a whole-day event is the day after its last day
            out += [f"DTSTART;VALUE=DATE:{date.fromisoformat(e['start']):%Y%m%d}",
                    f"DTEND;VALUE=DATE:{date.fromisoformat(e['end']) + timedelta(days=1):%Y%m%d}"]
        about = [e.get("note", "")] + [f"Deadline for {d['what']}: {d['date']}" for d in e.get("deadlines", [])]
        about += [f"Organiser: {e['organiser']}" if e.get("organiser") else "", e["url"]]
        out += [f"SUMMARY:{text(e['title'])}", f"LOCATION:{text(e['place'])}",
                f"DESCRIPTION:{text(chr(10).join(a for a in about if a))}", f"URL:{e['url']}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    return "\r\n".join(fold(x) for x in out + ["END:VCALENDAR"]) + "\r\n"


if __name__ == "__main__":
    events = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    docs = Path(sys.argv[2])
    check(events)
    events.sort(key=lambda e: (e["start"], e["title"]))
    coming = [e for e in events if e["start"] >= CALENDAR_FROM]
    (docs / "data" / "events.json").write_text(json.dumps(events, ensure_ascii=False, separators=(",", ":")), encoding="utf8", newline="\n")
    (docs / "events.ics").write_text(ics(coming), encoding="utf8", newline="")
    print(f"{len(events)} events, {len(coming)} of them in the calendar")
