# Northern-lights

Personal operating system for continuous improvement — career, fitness, learning, finance and life.

**Live site:** https://jaisharma-10.github.io/Northern-lights/

| | What it is | Open | Code |
|---|---|---|---|
| **Daily Tracker** | Short sprints for study, projects and habits | [Open app](https://jaisharma-10.github.io/Northern-lights/daily-tracker/) | [`daily-tracker/`](daily-tracker/) |
| **Financial Tracker** | Monthly expenses, emergency fund and SIP | [Open app](https://jaisharma-10.github.io/Northern-lights/financial-tracker/) | [`financial-tracker/`](financial-tracker/) |
| **job-agent** | Ranks LinkedIn and Naukri job alerts from Gmail | Runs on a laptop | [`job-agent/`](job-agent/) |

## Daily Tracker

A daily check-in built around short sprints: 15 days by default, or any length from 1 to 31. It has two tabs.

<p>
  <img src="screenshots/daily-tracker-day.png" width="300" alt="Day tab: main focus, four tracks with minutes, job applications and other activities">
  <img src="screenshots/daily-tracker-sprint.png" width="300" alt="Sprint tab: day-by-day grid, stats, goals and targets">
</p>

*Screenshots use sample data.*

**Day**: what you fill in each day

- A main focus, and what "done" looks like.
- Four tracks with optional minutes: Gym, DE concepts & interview (tag dbt, Snowflake, Databricks, SQL, Python or Interview Q&A), DE project, and DE questions (SQL and Python counters). Three of the four make a good day.
- A job applications counter, other activities (Reading, Editing, Going out, Training / class, plus your own) and a note.

**Sprint**: how it's going

- A day-by-day grid, consistency %, good-day streak, question totals and focused time (gym not counted).
- Goals with steps you can tick off.
- Targets with progress bars, such as questions solved, applications sent or gym days.
- A sprint review and a day-by-day plan.
- Settings and backup: sprint length, theme, targets, and export / import.

## Financial Tracker

A simple monthly money tracker for expenses, an emergency fund and a SIP. Months run from the 27th to the 26th. It has two tabs.

<p>
  <img src="screenshots/financial-tracker-spend.png" width="300" alt="Spend tab: amount left to spend, add expense form and expense list">
  <img src="screenshots/financial-tracker-plan.png" width="300" alt="Plan tab: monthly plan, emergency fund progress, SIP and expense budget">
</p>

*Screenshots use sample data.*

**Spend**: what you use each day

- What is left this month, and how much that is per day.
- A reminder when nothing has been logged for 3 days, the budget is overspent, or a category is running ahead.
- Add an expense with an amount and a category. Tap one to edit it, × to delete.

**Plan**: where the month's money goes

- Income split into expenses, emergency fund and SIP. These start empty: tap **Edit** to fill them in.
- Emergency fund progress, and about how many months remain to the goal (6 months of expenses unless you change it).
- Mark each transfer when you have made it. The app only keeps a record; it never moves money.
- A budget for each of seven categories, ₹49,000 in total until you change it. The next month starts with the same plan.
- CSV export, Backup and Restore.

## Install on Android

1. Open the [home page](https://jaisharma-10.github.io/Northern-lights/) in **Chrome** (not incognito).
2. Open an app and tap **Install app** on the page, or **⋮ → Install app**.
3. Open it once while online. After that it works offline.

After an update, open the app online, close it and open it again to get the new version.

Both apps keep your entries in the browser on your phone. Nothing you enter is sent to this site or stored in this repo, so export a backup from each app every week or two.

## job-agent

A Python CLI that reads LinkedIn and Naukri job-alert emails through the Gmail API, scores each job 0–100 against [`job-agent/config.json`](job-agent/config.json), tracks which skills employers ask for, and emails a daily digest. It never logs in to LinkedIn or Naukri. Setup and usage are in the [job-agent README](job-agent/README.md).

Credentials, tokens, job databases and logs are git-ignored and never committed.
