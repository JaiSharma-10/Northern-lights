# Northern-lights

Personal operating system for continuous improvement — career, fitness, learning, finance and life.

**Live site:** https://jaisharma-10.github.io/Northern-lights/

| | What it is | Open | Code |
|---|---|---|---|
| **Daily Tracker** | 15-day sprints for study, projects and habits | [Open app](https://jaisharma-10.github.io/Northern-lights/daily-tracker/) | [`daily-tracker/`](daily-tracker/) |
| **Financial Tracker** | Monthly spending cycles, budgets and savings | [Open app](https://jaisharma-10.github.io/Northern-lights/financial-tracker/) | [`financial-tracker/`](financial-tracker/) |
| **job-agent** | Ranks LinkedIn and Naukri job alerts from Gmail | Runs on a laptop | [`job-agent/`](job-agent/) |

## Daily Tracker

A daily check-in organised in 15-day sprints.

- Six focus tracks: Gym, DE concepts & interview (dbt, Snowflake, Databricks, SQL, Python), DE project (AWS lakehouse), DE questions (SQL / Python counters), Office POC, and AI / Claude for data engineering.
- Optional activities (Reading, Editing, Going out, Training / class, plus your own), and a quick note for each day.
- Sprint view: a 15-day grid, consistency %, a streak of good days (4+ of 6 tracks), question totals, focused time and topic coverage.
- Sprint goals and a sprint review for day 15.

## Financial Tracker

A spending tracker built around monthly cycles that start on payday (the 27th by default).

- Default budget of ₹49,000 a month across seven categories; change it any time under **Edit budgets**. Each new cycle starts with the previous cycle's budgets.
- Spent, left in budget, **safe to spend per day**, and savings against income.
- A pace line that says whether you are on track, and where you will end up at the current rate. Fixed costs such as rent are left out of pace and safe-per-day.
- Daily spending chart, category progress bars, search and filters, tap-to-edit expenses.
- CSV export, JSON backup and restore, and a 👁 button to blur amounts.

## Install on Android

1. Open the [home page](https://jaisharma-10.github.io/Northern-lights/) in **Chrome** (not incognito).
2. Open an app and tap **Install app** on the page, or **⋮ → Install app**.
3. Open it once while online. After that it works offline.

Both apps keep your entries in the browser on your phone. Nothing you enter is sent to this site or stored in this repo, so export a backup from each app every week or two.

## job-agent

A Python CLI that reads LinkedIn and Naukri job-alert emails through the Gmail API, scores each job 0–100 against [`job-agent/config.json`](job-agent/config.json), tracks which skills employers ask for, and emails a daily digest. It never logs in to LinkedIn or Naukri. Setup and usage are in the [job-agent README](job-agent/README.md).

Credentials, tokens, job databases and logs are git-ignored and never committed.
