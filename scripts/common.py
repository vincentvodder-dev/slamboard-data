"""Shared helpers: load the source data files, validate them, write REVIEW.md."""

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SLAM_KEYS = ("AO", "RG", "WIM", "USO")
TOURS = {"ATP", "WTA"}
CATEGORIES = {"grandSlam", "masters1000", "wta1000"}
SURFACES = {"hard", "clay", "grass"}
FIRST_YEAR = 1877  # first Wimbledon
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def save(name, obj):
    with open(DATA / name, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def load_all():
    return {
        "meta": load("meta.json"),
        "players": load("players.json"),
        "tournaments": load("tournaments.json"),
        "onThisDay": load("on-this-day.json"),
    }


def valid_day(month, day):
    try:
        dt.date(2024, month, day)  # leap year, so 29 February is allowed
        return True
    except (TypeError, ValueError):
        return False


def validate(src):
    """Return a list of human-readable problems. Empty list = OK."""
    errors = []
    this_year = dt.date.today().year

    def err(where, msg):
        errors.append(f"{where}: {msg}")

    meta = src["meta"]
    if meta.get("schemaVersion") != 1:
        err("meta.json", "schemaVersion must be 1")
    if meta.get("dataset") not in ("sample", "live"):
        err("meta.json", 'dataset must be "sample" or "live"')

    seen = set()
    for i, p in enumerate(src["players"]):
        where = f"players.json #{i + 1} ({p.get('name', '?')})"
        pid = p.get("id")
        if not isinstance(pid, str) or not pid:
            err(where, "missing id")
        elif pid in seen:
            err(where, f"duplicate id {pid}")
        seen.add(pid)
        if not isinstance(p.get("name"), str) or not p["name"].strip():
            err(where, "missing name")
        if not isinstance(p.get("initials"), str) or not 1 <= len(p["initials"]) <= 3:
            err(where, "initials must be 1-3 letters")
        country = p.get("country")
        if country is not None and not (isinstance(country, str) and re.fullmatch(r"[A-Z]{2}", country)):
            err(where, "country must be a 2-letter code like ES, or null")
        if p.get("tour") not in TOURS:
            err(where, "tour must be ATP or WTA")
        if not isinstance(p.get("active"), bool):
            err(where, "active must be true or false")
        if not isinstance(p.get("colorHex"), str) or not HEX.match(p["colorHex"]):
            err(where, "colorHex must look like #1F4E9C")
        slams = p.get("slams")
        if not isinstance(slams, dict):
            err(where, "slams missing")
            continue
        for key in slams:
            if key not in SLAM_KEYS:
                err(where, f"unknown Slam '{key}' (use AO, RG, WIM, USO)")
        for key in SLAM_KEYS:
            years = slams.get(key, [])
            if not isinstance(years, list) or not all(isinstance(y, int) for y in years):
                err(where, f"{key} must be a list of years")
                continue
            if len(set(years)) != len(years):
                err(where, f"{key} has the same year twice")
            for y in years:
                if not FIRST_YEAR <= y <= this_year:
                    err(where, f"{key} year {y} is out of range")

    seen = set()
    for i, t in enumerate(src["tournaments"]):
        where = f"tournaments.json #{i + 1} ({t.get('name', '?')})"
        if t.get("id") in seen:
            err(where, "duplicate id")
        seen.add(t.get("id"))
        for field in ("id", "name", "city", "country"):
            if not isinstance(t.get(field), str) or not t[field]:
                err(where, f"missing {field}")
        tours = t.get("tours")
        if not isinstance(tours, list) or not tours or not set(tours) <= TOURS:
            err(where, "tours must be a list with ATP and/or WTA")
        if t.get("category") not in CATEGORIES:
            err(where, f"category must be one of {sorted(CATEGORIES)}")
        if t.get("surface") not in SURFACES:
            err(where, f"surface must be one of {sorted(SURFACES)}")
        if not isinstance(t.get("datesConfirmed"), bool):
            err(where, "datesConfirmed must be true or false")
        try:
            start = dt.date.fromisoformat(t.get("start", ""))
            end = dt.date.fromisoformat(t.get("end", ""))
            if end < start:
                err(where, "end is before start")
            if (end - start).days > 30:
                err(where, "longer than 30 days")
        except (TypeError, ValueError):
            err(where, "start/end must be dates like 2027-01-17")

    seen = set()
    for i, s in enumerate(src["onThisDay"]):
        where = f"on-this-day.json #{i + 1} ({s.get('id', '?')})"
        if s.get("id") in seen:
            err(where, "duplicate id")
        seen.add(s.get("id"))
        if not valid_day(s.get("month"), s.get("day")):
            err(where, "month/day is not a real date")
        if not isinstance(s.get("year"), int) or not FIRST_YEAR <= s["year"] <= this_year:
            err(where, "year out of range")
        if not isinstance(s.get("title"), str) or not 1 <= len(s["title"]) <= 60:
            err(where, "title must be 1-60 characters")
        if not isinstance(s.get("text"), str) or not 1 <= len(s["text"]) <= 240:
            err(where, "text must be 1-240 characters")
        if not isinstance(s.get("approved"), bool):
            err(where, "approved must be true or false")

    return errors


def write_review(stories):
    """REVIEW.md lists every story waiting for approval, with Claude's fact check."""
    pending = sorted(
        (s for s in stories if not s.get("approved")),
        key=lambda s: (s["month"], s["day"], s["year"]),
    )
    lines = [
        "# Stories waiting for review",
        "",
        "These AI-written stories are **not shown in the app** until you approve them.",
        "Approve: Actions → *Approve stories* → Run workflow → type the ids (or `all-confirmed`).",
        "",
    ]
    if not pending:
        lines.append("Nothing to review right now. ✅")
    for s in pending:
        check = s.get("check") or {}
        date = dt.date(2024, s["month"], s["day"]).strftime("%-d %B")
        lines += [
            f"## {date} {s['year']} – {s['title']}",
            "",
            f"> {s['text']}",
            "",
            f"- **id:** `{s['id']}`",
            f"- **Claude's check:** {check.get('verdict', 'not checked')} – {check.get('notes', '')}",
        ]
        for url in check.get("sources", [])[:3]:
            lines.append(f"  - {url}")
        lines.append("")
    (ROOT / "REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(pending)
