# Northern-lights

Personal operating system for continuous improvement — career, fitness, learning, finance and life.

**Live site:** https://jaisharma-10.github.io/Northern-lights/

| | What it is | Open | Code |
|---|---|---|---|
| **Daily Tracker** | Short sprints for study, projects and habits | [Open app](https://jaisharma-10.github.io/Northern-lights/daily-tracker/) | [`daily-tracker/`](daily-tracker/) |
| **Financial Tracker** | Simple monthly spending against a ₹49,000 budget | [Open app](https://jaisharma-10.github.io/Northern-lights/financial-tracker/) | [`financial-tracker/`](financial-tracker/) |
| **job-agent** | Ranks LinkedIn and Naukri job alerts from Gmail | Runs on a laptop | [`job-agent/`](job-agent/) |

## Daily Tracker

A daily check-in with two tabs, **Day** and **Sprint**, organised in sprints (15 days by default, or any length from 1 to 31).

- Six focus tracks: Gym, DE concepts & interview (dbt, Snowflake, Databricks, SQL, Python), DE project (AWS lakehouse), DE questions (SQL / Python counters), Office POC, and AI / Claude for data engineering.
- Optional activities (Reading, Editing, Going out, Training / class, plus your own), and a quick note for each day.
- Sprint view: a day-by-day grid, consistency %, a streak of good days (4+ of 6 tracks), question totals, focused time (gym excluded).
- Sprint theme, a plan for each day, goals with steps, outcome targets with progress bars, and a sprint review.
- A job applications counter, and an optional annual review.

## Financial Tracker

A simple monthly spending tracker. Months run from the 27th to the 26th.

- Default budget of ₹49,000 across seven categories: Rent + essentials, Groceries, Transport / Auto, Food + Zomato + Coffee, Social + Entertainment, Miscellaneous, Buffer. Tap **Edit** to change an amount; the next month starts with the same budget.
- Spent, left, and how much you can spend per day for the rest of the month.
- Add an expense in two taps (amount, category), tap one to edit it, × to delete.
- CSV export, plus Backup and Restore.

## Install on Android

1. Open the [home page](https://jaisharma-10.github.io/Northern-lights/) in **Chrome** (not incognito).
2. Open an app and tap **Install app** on the page, or **⋮ → Install app**.
3. Open it once while online. After that it works offline.

Both apps keep your entries in the browser on your phone. Nothing you enter is sent to this site or stored in this repo, so export a backup from each app every week or two.

## job-agent

A Python CLI that reads LinkedIn and Naukri job-alert emails through the Gmail API, scores each job 0–100 against [`job-agent/config.json`](job-agent/config.json), tracks which skills employers ask for, and emails a daily digest. It never logs in to LinkedIn or Naukri. Setup and usage are in the [job-agent README](job-agent/README.md).

Credentials, tokens, job databases and logs are git-ignored and never committed.
