"""Build the HTML digest (used for the local report file and the email)."""
import json
from datetime import date
from html import escape

from skills import CATEGORY, RESOURCE

CELL = "padding:6px 8px;border-bottom:1px solid #e5e7eb;vertical-align:top;font-size:13px"
HEAD = "padding:6px 8px;border-bottom:2px solid #111827;text-align:left;font-size:12px;color:#374151"
TIER_COLOR = {"Strong": "#047857", "Good": "#b45309", "Low": "#6b7280"}


def _job_rows(jobs) -> str:
    rows = []
    for j in jobs:
        matched, gaps = json.loads(j["matched"]), json.loads(j["gaps"])
        basic = json.loads(j["basic"])
        star = "&#9733; " if j["dream"] else ""
        rows.append(
            f'<tr><td style="{CELL};font-weight:700;color:{TIER_COLOR[j["tier"]]}">{j["score"]}</td>'
            f'<td style="{CELL}">{star}<a href="{escape(j["url"])}">{escape(j["title"])}</a><br>'
            f'<span style="color:#6b7280">{escape(j["company"] or "")} &middot; {escape(j["location"] or "")}'
            f' &middot; {j["source"]}</span></td>'
            f'<td style="{CELL}">{escape(", ".join(matched)) or "-"}'
            f'{"<br><i>basic: " + escape(", ".join(basic)) + "</i>" if basic else ""}</td>'
            f'<td style="{CELL};color:#b91c1c">{escape(", ".join(gaps)) or "-"}</td></tr>')
    return "\n".join(rows)


def _job_table(jobs) -> str:
    return (f'<table style="border-collapse:collapse;width:100%"><tr><th style="{HEAD}">Score</th>'
            f'<th style="{HEAD}">Job</th><th style="{HEAD}">You have</th><th style="{HEAD}">Gaps</th></tr>'
            f'{_job_rows(jobs)}</table>')


def _gaps_table(demand, profile, basis) -> str:
    """Skills the sample asks for that you lack or know only a little, most demanded first."""
    mine = {s.lower() for s in profile["my_skills"]}
    basic = {s.lower() for s in profile.get("basic_skills", [])}
    gaps = [d for d in demand if d["skill"].lower() not in mine][:8]
    if not gaps:
        return "<p>No gaps found: you have every skill the sample mentions.</p>"
    rows = []
    for d in gaps:
        s = d["skill"]
        status, color = ("basic", "#b45309") if s.lower() in basic else ("not yet", "#b91c1c")
        title, url = RESOURCE.get(s, ("", ""))
        learn = f'<a href="{url}">{escape(title)}</a>' if url else ""
        rows.append(f'<tr><td style="{CELL}">{escape(s)}<br><span style="color:#6b7280">{CATEGORY.get(s, "")}</span></td>'
                    f'<td style="{CELL}">{d["share"] * 100:.0f}% ({d["jobs"]})</td>'
                    f'<td style="{CELL};color:{color}">{status}</td><td style="{CELL}">{learn}</td></tr>')
    return (f'<p style="color:#6b7280;font-size:12px">Compared with {escape(basis)}. Learn the first rows first: '
            f'the higher the share, the more jobs it unlocks.</p>'
            f'<table style="border-collapse:collapse;width:100%"><tr><th style="{HEAD}">Skill</th>'
            f'<th style="{HEAD}">Asked in</th><th style="{HEAD}">You</th><th style="{HEAD}">Where to learn</th></tr>'
            f'{"".join(rows)}</table>')


def _demand_table(demand, total, profile, basis="") -> str:
    mine = {s.lower() for s in profile["my_skills"]}
    basic = {s.lower() for s in profile.get("basic_skills", [])}
    rows = []
    for d in demand[:20]:
        s = d["skill"]
        status = ("&#10003; have" if s.lower() in mine else "basic" if s.lower() in basic else "learn")
        color = "#047857" if status.startswith("&#10003;") else "#b45309" if status == "basic" else "#b91c1c"
        change = "" if d["change"] is None else f'{d["change"] * 100:+.0f} pts'
        title, url = RESOURCE.get(s, ("", ""))
        learn = f'<a href="{url}">{escape(title)}</a>' if status != "&#10003; have" and url else ""
        rows.append(f'<tr><td style="{CELL}">{escape(s)}<br><span style="color:#6b7280">{CATEGORY.get(s, "")}'
                    f'</span></td><td style="{CELL}">{d["share"] * 100:.0f}% ({d["jobs"]})</td>'
                    f'<td style="{CELL}">{change}</td><td style="{CELL};color:{color}">{status}</td>'
                    f'<td style="{CELL}">{learn}</td></tr>')
    sample = escape(basis) if basis else f"the {total} jobs seen in the last 30 days"
    return (f'<p style="color:#6b7280;font-size:12px">Share of {sample} that mention each skill. '
            f'Trend compares with the 30 days before (it fills in after about a month).</p>'
            f'<table style="border-collapse:collapse;width:100%"><tr><th style="{HEAD}">Skill</th>'
            f'<th style="{HEAD}">Demand</th><th style="{HEAD}">Trend</th><th style="{HEAD}">You</th>'
            f'<th style="{HEAD}">Where to learn</th></tr>{"".join(rows)}</table>')


def build_quiet(stats: dict, below_cutoff: int, demand: list[dict], total: int) -> str:
    """Short 'agent ran, nothing new' email, so a quiet day is distinguishable from a broken task."""
    top = ", ".join(f'{escape(d["skill"])} {d["share"] * 100:.0f}%' for d in demand[:5]) or "not enough data yet"
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:600px;margin:auto;color:#111827">'
        f'<h3 style="margin-bottom:4px">No new job matches - {date.today():%d %b %Y}</h3>'
        '<p>The job agent ran normally. It had nothing new to send.</p>'
        f'<ul><li>{stats["emails"]} Naukri/LinkedIn emails checked since the last run</li>'
        f'<li>{stats["new_jobs"]} new jobs found</li>'
        f'<li>{below_cutoff} unsent jobs scored below your cut-off (kept for skill trends)</li></ul>'
        f'<p style="color:#6b7280;font-size:13px">Skills most often asked for ({total} jobs, last 30 days): {top}</p>'
        '</div>')


def build_digest(jobs, demand, total, profile, coach_html: str | None, stats: dict) -> str:
    dream = [j for j in jobs if j["dream"]]
    top = [j for j in jobs if not j["dream"]]
    parts = [
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:900px;margin:auto;color:#111827">',
        f'<h2 style="margin-bottom:4px">Job digest - {date.today():%d %b %Y}</h2>',
        f'<p style="color:#6b7280;margin-top:0">{stats["emails"]} alert emails read, {stats["new_jobs"]} new jobs'
        f'{", " + str(stats["market_jobs"]) + " new market jobs" if stats.get("market_jobs") else ""}, '
        f'{len(jobs)} above your score threshold.</p>',
    ]
    if dream:
        parts += ['<h3>&#9733; Dream companies</h3>', _job_table(dream)]
    parts += ['<h3>Top matches</h3>', _job_table(top) if top else "<p>No new matches this time.</p>"]
    if coach_html:
        parts += ['<h3 style="margin-top:28px">AI coach</h3>',
                  f'<div style="background:#f9fafb;padding:12px 16px;border-radius:8px">{coach_html}</div>']
    basis = stats.get("basis", "")
    parts += ['<h3 style="margin-top:28px">Your biggest skill gaps</h3>', _gaps_table(demand, profile, basis),
              '<h3 style="margin-top:28px">Skills in demand</h3>', _demand_table(demand, total, profile, basis),
              '<p style="color:#9ca3af;font-size:11px;margin-top:24px">Adzuna listings carry only a short description '
              'and LinkedIn alerts list almost no skills, so counts are a floor, not an exact figure. Use '
              '<code>score-jd</code> on a full job description for a precise match.</p></div>']
    return "\n".join(parts)
