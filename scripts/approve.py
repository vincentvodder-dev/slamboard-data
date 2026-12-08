"""Approve or reject AI-drafted stories.

  python scripts/approve.py approve all-confirmed      # every draft Claude marked "confirmed"
  python scripts/approve.py approve 2008-07-06-...,... # specific ids (comma-separated)
  python scripts/approve.py reject 2008-07-06-...      # delete drafts
"""

import argparse
import sys

from common import load, save, write_review


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["approve", "reject"])
    ap.add_argument("ids", help='comma-separated ids, or "all-confirmed"')
    args = ap.parse_args()

    stories = load("on-this-day.json")
    pending = [s for s in stories if not s.get("approved")]

    if args.ids.strip() == "all-confirmed":
        chosen = {s["id"] for s in pending if (s.get("check") or {}).get("verdict") == "confirmed"}
    else:
        chosen = {i.strip() for i in args.ids.split(",") if i.strip()}
        unknown = chosen - {s["id"] for s in pending}
        if unknown:
            print("Not found among stories waiting for review: " + ", ".join(sorted(unknown)))
            sys.exit(1)

    if not chosen:
        print("Nothing to do.")
        return

    if args.action == "approve":
        for s in stories:
            if s["id"] in chosen:
                s["approved"] = True
    else:
        stories = [s for s in stories if s["id"] not in chosen]

    save("on-this-day.json", stories)
    left = write_review(stories)
    print(f"{args.action.capitalize()}d {len(chosen)} stories. Still waiting for review: {left}.")


if __name__ == "__main__":
    main()
