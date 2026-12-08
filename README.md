# Slamboard data

The data behind the Slamboard iOS app. Every night a GitHub Actions job checks the data
and publishes one file, `app-data.json`, to GitHub Pages. The app reads only that file.

## Files you edit

| File | What |
|---|---|
| `data/players.json` | Players and their Slam titles (years per Slam: `AO`, `RG`, `WIM`, `USO`) |
| `data/tournaments.json` | Season calendar. Set `datesConfirmed` to `true` once dates are official |
| `data/on-this-day.json` | History stories. Only `"approved": true` stories reach the app |
| `data/meta.json` | `dataset`: `"sample"` shows a "Sample data" badge in the app; change to `"live"` when the data is checked |

Edit a file directly on github.com (pencil icon → *Commit changes*). It is checked and
published within a few minutes. If something is wrong, nothing is published and you get an email.

## Workflows

| Workflow | When | What |
|---|---|---|
| **Nightly** | 03:15 UTC every night | Publishes the data, then asks Claude to draft and fact-check stories for the next 7 days that have none |
| **Publish data** | When a data file changes | Checks and publishes |
| **Approve stories** | When you run it | Approves or rejects stories listed in `REVIEW.md`, then publishes |

## Safety rules built in

- Data with errors (impossible years, broken colours, bad dates …) is never published.
- If a player disappears or loses titles compared with the live file, nothing is published.
  (Removed something on purpose? Run *Publish data* with `--allow-removals` in `scripts/build.py`'s call.)
- AI-written stories are saved as `"approved": false, "author": "ai"` with Claude's fact check,
  and are never shown in the app until you approve them.
- No data comes from Jeff Sackmann's datasets (non-commercial licence).
