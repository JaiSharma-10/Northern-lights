# Job Alert Agent

Reads your LinkedIn and Naukri job-alert emails from Gmail, ranks each job against your profile,
tracks which technologies employers ask for, and emails you a digest. An optional Claude "coach"
picks the jobs to apply to first and writes a 4-week learning plan for your biggest skill gaps.

It never logs in to LinkedIn or Naukri. It only reads the alert emails those sites already send you.

```
Gmail alerts ─► parse job cards ─► score vs config.json ─► SQLite (jobs.db)
                                                    │
                       skill demand over 30 days ◄──┘──► HTML digest ─► reports/ + email to you
                                                               ▲
                                        Claude coach (--coach) ┘
```

## 1. Create Gmail API credentials (one time, about 10 minutes)

1. Go to https://console.cloud.google.com and create a project, for example `job-agent`.
2. **APIs & Services → Library**: search for **Gmail API** and click **Enable**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform): choose **External**, fill in the
   app name and your email, and under **Audience / Test users** add your own Gmail address.
4. **Credentials → Create credentials → OAuth client ID → Desktop app**. Download the JSON file,
   rename it `credentials.json` and put it in this folder.

The agent asks for two permissions: **read** Gmail (to read alerts) and **send** (to email the
digest to yourself). You approve them in your own browser the first time it runs. You can revoke
access at any time at https://myaccount.google.com/permissions.

> While the Google app is in "Testing" status, Google expires the login after 7 days. The agent then
> opens the browser again to re-approve. Run it manually once a week, or publish the app in the
> consent screen settings.

## 2. Install

Use a short folder path for the virtual environment. Windows path-length limits break the install
in deep folders. These commands are for PowerShell, run from this folder.

```powershell
py -3.13 -m venv "$env:USERPROFILE\.venvs\job-agent"
```

```powershell
& "$env:USERPROFILE\.venvs\job-agent\Scripts\python.exe" -m pip install -r requirements.txt
```

The commands below use `python` to mean `& "$env:USERPROFILE\.venvs\job-agent\Scripts\python.exe"`.
To make that true in a PowerShell window, run this first:

```powershell
Set-Alias python "$env:USERPROFILE\.venvs\job-agent\Scripts\python.exe"
```

## 3. Personalise `config.json`

- `my_skills`: skills you can defend in an interview. `basic_skills`: skills you know only a little.
  Names must match those in `skills.py`.
- `target_titles`, `exclude_title_keywords`, `preferred_locations`: what to promote or bury.
- `dream_companies`: these always appear at the top of the digest with a ★.
- `gmail.query`: a normal Gmail search. If you made a Gmail label for alerts, you can use
  `label:job-alerts newer_than:14d` instead.
- `digest.min_score`: jobs below this score (0-100) are left out of the digest.
- `digest.min_score_by_source`: a different cut-off per source. LinkedIn alert emails list no skills,
  so a good LinkedIn match scores lower; it defaults to `{"linkedin": 35}`.

## 4. Run it

```bash
python agent.py run --sample
```
Tries everything on the made-up emails in `samples/`, without touching Gmail.

```powershell
python -m unittest discover tests
```
Runs the offline tests for the parser, scoring, storage and HTML escaping. Run it after any code change.

```bash
python agent.py dump
```
Saves 10 real alert emails to `debug/` and shows how many jobs were parsed from each. Run this first
to confirm the parser understands your alerts.

```bash
python agent.py run --email
```
Reads new alerts, writes `reports/digest-<date>.html` and emails it to your own address. Each job is
sent once.

```bash
python agent.py score-jd path\to\jd.txt --company "Acme" --location Bengaluru
```
Paste a full job description into a text file to get an exact match score, gaps and where to learn them.

### How scoring works (0-100)

| Signal | Points |
|---|---|
| Senior/Lead/Staff engineer title | +30 (other target titles +20) |
| Each of your skills mentioned | +8 (+4 for basic skills), up to 40 |
| Preferred location or remote | +15 |
| Experience range includes your years | +10 (−10 if it needs 3+ more years) |
| Dream company | +15 |
| Excluded title word (intern, analyst…) | −40 |

70 and above is **Strong**, 50–69 is **Good**.

## 5. AI coach (optional)

1. Create an API key at https://console.anthropic.com and set it once:
   ```powershell
   setx ANTHROPIC_API_KEY "your-key"
   ```
   Open a new PowerShell window afterwards so it picks up the variable.
2. Add `--coach`:
   ```bash
   python agent.py run --email --coach
   ```

It sends Claude (`claude-opus-5-5`) your skill list, the top 15 jobs (title, company, location,
matched skills and gaps) and the skill-demand counts. It does not send email bodies or your contact
details. One run costs a few US cents. Weekly is enough.

## 6. Schedule it (Windows Task Scheduler)

**Already set up (2026-11-03, updated 2026-11-04):** a task named **JobAgent Daily** runs every day at
8:30 AM. It starts `run_hidden.vbs` (no window to close by accident), which runs `run_scheduled.cmd`,
which runs `agent.py run --email` and appends the output and exit code to `scheduled.log`. If the PC is
off or asleep at 8:30, it runs as soon as it's available. It also runs on battery, and skips runs with no
network.

**Retries:** if a run fails (typically because the PC just woke up and DNS or Wi-Fi isn't ready yet,
which gives `exit code 1` and a `NameResolutionError` in the log), `run_scheduled.cmd` waits 60 seconds
and tries again, up to 5 attempts. Task Scheduler is also set to restart a failed task up to 3 times,
10 minutes apart. Each attempt is logged as `(attempt N of 5)`. A digest is limited to the top 30 jobs
(`digest.top_n`); the rest roll into the next run.

You get an email every day the task runs. With new matches it's the digest ("Job digest: N
matches"). With none, it's a short note, "Job digest: no new matches today", showing how many
emails were checked. At most one note is sent a day, and none if a digest already went out. So a
morning with no email at all means something is wrong; check `scheduled.log`.

Task Scheduler's **Last Run Result** `0x0` (or 0) means success. `0xC000013A` means the run was
interrupted, for example its window was closed. The hidden launcher was added to prevent that.

```powershell
Get-ScheduledTask -TaskName "JobAgent Daily" | Get-ScheduledTaskInfo
```
Shows the last and next run (`LastTaskResult` 0 means success).

```powershell
Get-Content .\scheduled.log -Tail 10
```
Shows what recent runs did.

```powershell
Start-ScheduledTask -TaskName "JobAgent Daily"
```
Runs it now.

```powershell
Unregister-ScheduledTask -TaskName "JobAgent Daily" -Confirm:$false
```
Removes the schedule.

To add a weekly coach run as well (once you have an API key), or to recreate the tasks by hand, run
this in PowerShell from this folder:

```powershell
$py = "$env:USERPROFILE\.venvs\job-agent\Scripts\python.exe"
$daily = New-ScheduledTaskAction -Execute $py -Argument "agent.py run --email" -WorkingDirectory $PWD
$weekly = New-ScheduledTaskAction -Execute $py -Argument "agent.py run --email --coach" -WorkingDirectory $PWD
Register-ScheduledTask -TaskName "JobAgent Daily" -Action $daily -Trigger (New-ScheduledTaskTrigger -Daily -At 8:30am)
Register-ScheduledTask -TaskName "JobAgent Coach" -Action $weekly -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 9am)
```

The PC must be on at that time. Run `dump` or `run` by hand once first, so the Google login is done
before the scheduled runs need it.

## If the daily email stops

Task Scheduler's **Last Run Result** `0` does not prove the agent ran. Check `scheduled.log` and your inbox.

1. **Google sign-in expired** (the usual cause). While your Google app has "Testing" status, Google ends the
   login every 7 days. A scheduled run then stops at once with exit code 2, writes `SIGN-IN NEEDED` in
   `scheduled.log` and shows a popup. Fix it by running `python agent.py dump` in PowerShell and approving
   the page in your browser. To stop the weekly expiry, in Google Cloud open **Google Auth Platform ->
   Audience** and click **Publish app** (to "In production"). For personal use you'll see an "unverified
   app" warning once; click **Advanced -> Go to Job Agent**. Refresh tokens then no longer expire after 7 days.
2. **No network right after wake**: retried automatically (see Retries above).
3. **A stuck process** from a run that never ended can keep `scheduled.log` open and make later runs do
   nothing while still reporting success. Look for it, and stop it by process id:
   ```powershell
   Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'agent.py|run_scheduled' } | Select-Object ProcessId, Name, CreationDate
   ```
   ```powershell
   Stop-Process -Id <ProcessId> -Force
   ```
   The agent now sets a 60-second network timeout and never waits for a browser when run by the scheduler,
   so this should not recur.

## Market data: see the whole data-engineering market, not just Snowflake

Your alerts are keyword-picked (mostly Snowflake), so skill demand computed from them is skewed. To
measure the wider market, the agent also pulls two legitimate sources once a day (`--no-market` skips it):

- **Greenhouse** public job boards of companies listed in `sources.greenhouse.boards` (no key needed).
  Full job descriptions. It only covers companies that use Greenhouse, mostly global product companies
  with India offices (Databricks, Okta, Sigmoid, Druva, Zenoti, Anaplan and others). Add a company by its
  board name: in `https://boards.greenhouse.io/<name>` or `https://job-boards.greenhouse.io/<name>`, use
  `<name>`. A wrong name prints a warning and is skipped.
- **Adzuna** job-search API, India (`sources.adzuna`). Free key, about 1,000 calls a month; the default
  config uses about 14 a day. Results are short snippets, so skill counts are a floor.

The digest then shows **Your biggest skill gaps** (skills the sample asks for that you lack or know only
a little, most-demanded first, with a learning link) and **Skills in demand**, both computed from the market sample
once it has at least `market.min_jobs` jobs (default 30), limited to roles asking for `market.experience`
years (default 3-10; jobs that state no experience are kept). Until then they use your own alerts and say
so. Add `"naukri"` and `"linkedin"` to `market.sources` once neutral alerts (below) have collected enough jobs.

### Set up the Adzuna key (one time)

1. Register at https://developer.adzuna.com and create an application. It gives you an **app id** and an **app key**.
2. In this folder, create a file named `.env` (use Notepad and, in Save as, choose **All files** so it isn't
   `.env.txt`) with these two lines, filled in with your values:
   ```
   ADZUNA_APP_ID=your-app-id
   ADZUNA_APP_KEY=your-app-key
   ```
   `.env` is gitignored. Never paste the key into a chat or commit it. A scheduled task can't see
   variables set with `setx` until you sign out and back in, so the file is more reliable.
3. Test it: `python agent.py run --preview`. You should no longer see "Adzuna skipped". If you see
   "Adzuna rejected the app id / key", re-check both values. If it says there is no search for country
   code `in`, Adzuna doesn't cover India under that code; tell me and we'll switch source.

### Neutral job alerts (do this in the portals)

Keep your Snowflake alerts, and add broad ones so the sample isn't Snowflake-only. Use **Daily** email on each.

| Alert keywords | Why |
|---|---|
| `Data Engineer` | The broadest view |
| `Azure Data Engineer` | Azure-stack demand |
| `AWS Data Engineer` | AWS demand (your biggest skill gap) |
| `Databricks` or `PySpark Data Engineer` | Spark and lakehouse demand |
| `Data Engineer Airflow` | Orchestration demand |
| `Analytics Engineer` | dbt and modeling roles |

On **Naukri**: search the keywords, set Experience to about 5-8 years and Location to your cities, then
**Create Job Alert**. On **LinkedIn**: search the keywords, filter **Date posted** to Past 24 hours and
**Experience level** to Mid-Senior, then turn on **Set alert**. The menus move around, so look for the bell or alert
icon on the results page.

## Tracking technology demand

Every job's skills are stored with the date it was seen. The digest's **Skills in demand** table shows:

- **Demand**: the share of jobs in the last 30 days that mention the skill.
- **Trend**: the change against the 30 days before. This fills in after about a month of alerts.
- **You**: ✓ have, basic, or learn.
- **Where to learn**: official learning hubs (Snowflake University, dbt Learn, AWS Skill Builder,
  Astronomer Academy, Databricks Academy and others).

The coach turns the top gaps into a weekly learning plan with a small hands-on project each week.

## Limits

- LinkedIn alert emails list mostly title, company and location, so skill demand leans on Naukri's
  skill tags and on job titles. Use `score-jd` on full job descriptions for a precise picture.
- Alert email layouts change. If `dump` shows 0 jobs for an email, the parser needs a tweak.
- `credentials.json`, `token.json` and `jobs.db` are personal. Don't share or commit them
  (`.gitignore` already excludes them).
