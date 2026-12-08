"""Validate the source data and build the single file the app reads: public/app-data.json.

Exits with an error (so nothing is published and yesterday's file stays live) if:
- any source file has a problem, or
- the new data looks broken compared to what is published now
  (a player disappeared or lost titles, or many players vanished).
"""

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

from common import ROOT, load_all, validate, write_review


def fetch_previous(url):
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.load(r)
    except Exception as e:  # first deploy, or Pages briefly down: don't block
        print(f"Note: could not read the published file ({e}); skipping comparison.")
        return None


def compare(previous, players):
    """Titles never disappear. A drop means the new data is wrong."""
    problems = []
    new = {p["id"]: p for p in players}
    old_players = previous.get("players", [])
    for old in old_players:
        current = new.get(old["id"])
        if current is None:
            problems.append(f"{old['name']} was removed")
            continue
        old_total = sum(len(v) for v in old["slams"].values())
        new_total = sum(len(v) for v in current["slams"].values())
        if new_total < old_total:
            problems.append(f"{old['name']} went from {old_total} to {new_total} Slam titles")
    if old_players and len(players) < 0.8 * len(old_players):
        problems.append(f"player count fell from {len(old_players)} to {len(players)}")
    return problems


def summary(text):
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "public" / "app-data.json"))
    ap.add_argument("--previous-url", default="")
    ap.add_argument("--allow-removals", action="store_true",
                    help="Use once if you removed a player or title on purpose.")
    args = ap.parse_args()

    src = load_all()
    errors = validate(src)
    if errors:
        summary("## ❌ Data problems – nothing published, yesterday's file is still live\n")
        summary("\n".join(f"- {e}" for e in errors))
        sys.exit(1)

    previous = fetch_previous(args.previous_url)
    if previous and not args.allow_removals:
        problems = compare(previous, src["players"])
        if problems:
            summary("## ❌ New data looks wrong – nothing published, yesterday's file is still live\n")
            summary("\n".join(f"- {p}" for p in problems))
            sys.exit(1)

    approved = [
        {k: s[k] for k in ("id", "month", "day", "year", "title", "text")} | {"approved": True}
        for s in src["onThisDay"]
        if s["approved"]
    ]
    out = {
        "schemaVersion": src["meta"]["schemaVersion"],
        "generatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "dataset": src["meta"]["dataset"],
        "players": src["players"],
        "onThisDay": approved,
        "tournaments": sorted(src["tournaments"], key=lambda t: t["start"]),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    pending = write_review(src["onThisDay"])

    summary("## ✅ app-data.json built\n")
    summary(f"- Players: {len(out['players'])}")
    summary(f"- Approved stories: {len(approved)} (waiting for review: {pending})")
    summary(f"- Tournaments: {len(out['tournaments'])}")
    summary(f"- Size: {out_path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
