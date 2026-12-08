"""Ask Claude to draft On This Day stories for upcoming days that have none, then fact-check each one.

Every draft is saved with "approved": false and "author": "ai", so the app never shows it
until a human approves it. Drafts that the fact check calls wrong are thrown away.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

import anthropic

from common import load, save, write_review

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
WEB_SEARCH = {"type": "web_search_20260209", "name": "web_search", "max_uses": 5}

DRAFT_SYSTEM = """You are a careful tennis historian writing for a tennis fan app.
You write one short "On This Day" story for a given calendar day.
Rules:
- Only professional tennis: Slams, ATP/WTA tour events, Davis Cup, Billie Jean King Cup, Olympics.
- The event must have happened on exactly that day and month (local date at the venue).
  Use web search to confirm the exact date. If you cannot confirm a notable event, say found=false.
- Facts only. No quotes from articles, no opinions presented as facts, no invented numbers.
- English, plain and lively. title: at most 40 characters. text: at most 170 characters, one or two sentences.
- Do not repeat any event listed under "Already used".
Finish your reply with one JSON object and nothing after it:
{"found": true/false, "year": 1988, "title": "...", "text": "...", "date_evidence": "how you confirmed the date"}"""

CHECK_SYSTEM = """You fact-check one short tennis history claim for a fan app.
Use web search. Check the exact date (day, month, year), names, places, scores and numbers.
verdict: "confirmed" only if reliable sources support every detail; "doubtful" if anything is
unverified or slightly off; "wrong" if a key fact (date, winner, event) is false.
Finish your reply with one JSON object and nothing after it:
{"verdict": "confirmed|doubtful|wrong", "notes": "one or two sentences", "sources": ["https://..."]}"""


def ask(client, system, prompt):
    """One request with web search. Returns the JSON object at the end of Claude's reply, or None."""
    messages = [{"role": "user", "content": prompt}]
    response = None
    for _ in range(4):  # web search may pause a long turn; continue it
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": "high"},
            system=system,
            tools=[WEB_SEARCH],
            messages=messages,
        )
        if response.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": response.content}]

    if response is None or response.stop_reason in ("refusal", "pause_turn", "max_tokens"):
        print(f"  stopped: {response.stop_reason if response else 'no response'}")
        return None

    text = "".join(b.text for b in response.content if b.type == "text")
    match = re.search(r"\{[^{}]*\}\s*$", text.strip().rstrip("`").strip())
    if not match:
        print("  no JSON at the end of the reply")
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        print("  JSON could not be read")
        return None


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7, help="look this many days ahead")
    ap.add_argument("--max", type=int, default=3, help="draft at most this many stories per run")
    args = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set; skipping drafts.")
        return

    client = anthropic.Anthropic()
    stories = load("on-this-day.json")
    taken = {(s["month"], s["day"]) for s in stories}
    used = [f"{s['year']}: {s['title']}" for s in stories]

    today = dt.datetime.now(dt.timezone.utc).date()
    targets = []
    for offset in range(1, args.days + 1):
        day = today + dt.timedelta(days=offset)
        if (day.month, day.day) not in taken:
            targets.append(day)
    targets = targets[: args.max]
    if not targets:
        print("Every upcoming day already has a story.")

    added, rejected = [], []
    for day in targets:
        label = day.strftime("%-d %B")
        print(f"Drafting {label} …")
        try:
            draft = ask(client, DRAFT_SYSTEM,
                        f"Calendar day: {label}\n\nAlready used:\n" + "\n".join(used))
            if not draft or not draft.get("found"):
                print("  no confident story found")
                continue
            year = int(draft["year"])
            title = str(draft["title"]).strip()[:60]
            text = str(draft["text"]).strip()[:240]

            claim = f"On {label} {year}: {title}. {text}"
            print(f"  checking: {claim}")
            check = ask(client, CHECK_SYSTEM, claim) or {"verdict": "doubtful", "notes": "Fact check failed to run."}
        except anthropic.APIError as e:
            # Errors here never block publishing; the job just tries again tomorrow.
            print(f"  API error: {e}")
            continue

        verdict = check.get("verdict", "doubtful")
        if verdict == "wrong":
            rejected.append(f"{claim} – {check.get('notes', '')}")
            continue

        story = {
            "id": f"{year}-{day.month:02d}-{day.day:02d}-{slug(title)}",
            "month": day.month,
            "day": day.day,
            "year": year,
            "title": title,
            "text": text,
            "approved": False,
            "author": "ai",
            "check": {
                "verdict": verdict,
                "notes": str(check.get("notes", ""))[:400],
                "sources": [str(u) for u in check.get("sources", [])][:5],
                "model": MODEL,
                "checkedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            },
        }
        stories.append(story)
        used.append(f"{year}: {title}")
        added.append(f"{label} {year} – {title} ({verdict})")

    save("on-this-day.json", stories)
    pending = write_review(stories)

    report = ["## On This Day drafts", ""]
    report += [f"- Added for review: {a}" for a in added] or ["- No new drafts"]
    report += [f"- Thrown away (fact check said wrong): {r}" for r in rejected]
    report.append(f"\nStories waiting for your review: {pending} (see REVIEW.md)")
    print("\n".join(report))
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write("\n".join(report) + "\n")


if __name__ == "__main__":
    try:
        main()
    except anthropic.AuthenticationError:
        print("The ANTHROPIC_API_KEY secret is wrong or expired.")
        sys.exit(1)
