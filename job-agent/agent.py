"""Job alert agent: read LinkedIn/Naukri alerts from Gmail, rank them, track skill demand.

  python agent.py run                 read new alerts, save an HTML digest in reports/
  python agent.py run --email         ...and email the digest to yourself
  python agent.py run --coach         ...and add Claude's advice and learning plan
  python agent.py run --sample        use the emails in samples/ instead of Gmail
  python agent.py run --no-market     skip the Adzuna/Greenhouse fetch (it runs once a day otherwise)
  python agent.py run --preview       real Gmail, but don't mark jobs as sent (for testing)
  python agent.py score-jd jd.txt     score one full job description against your profile
  python agent.py dump                save raw alert emails to debug/ (to check the parser)
"""
import argparse
import json
import socket
import sys
from datetime import date
from pathlib import Path

from gmail_client import SignInRequired
from parsers import detect_source, parse_alert
from report import build_digest, build_quiet
from scoring import score_job
from skills import RESOURCE, extract_skills
from sources import fetch_all
from store import Store

HERE = Path(__file__).parent
EXIT_SIGN_IN = 2  # run_scheduled.cmd / run_hidden.vbs rely on this code: no retry, show an alert


def load_config() -> dict:
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def sample_alerts():
    for f in sorted((HERE / "samples").glob("*.html")):
        sender = "jobalerts-noreply@linkedin.com" if "linkedin" in f.name else "naukrialerts@naukri.com"
        yield f"sample:{f.name}", sender, date.today().isoformat(), f.read_text(encoding="utf-8")


def market_demand(store: Store, market: dict) -> tuple[list[dict], int, str]:
    """Skill demand over the market sample (Adzuna/Greenhouse by default, experience-filtered).

    Your own alerts are keyword-picked (mostly Snowflake), so they are only used when the market
    sample is still too small. Returns (demand, job count, plain-English description of the sample).
    """
    sources = market.get("sources")
    exp = tuple(market["experience"]) if market.get("experience") else None
    demand, total = store.skill_demand(30, sources, exp)
    if sources and total >= market.get("min_jobs", 30):
        years = f", asking for {exp[0]}-{exp[1]} years" if exp else ""
        return demand, total, f"{total} jobs from {' + '.join(sources)} in the last 30 days{years}"
    demand, total = store.skill_demand(30)
    return demand, total, (f"{total} jobs from your own alerts, which are keyword-picked, so treat this as "
                           f"skewed: the wider market sample has fewer than {market.get('min_jobs', 30)} jobs so far")


def run(args, cfg):
    profile = cfg["profile"]
    gmail = None  # sign in first: if Google needs a new sign-in there is no point opening the database
    if args.sample:
        alerts = sample_alerts()
    else:
        from gmail_client import Gmail
        gmail = Gmail(HERE)
        alerts = gmail.alerts(cfg["gmail"]["query"], cfg["gmail"]["max_messages"])
    store = Store(str(HERE / ("jobs-sample.db" if args.sample else "jobs.db")))

    stats = {"emails": 0, "new_jobs": 0}
    for msg_id, sender, seen_on, body in alerts:
        if store.is_processed(msg_id) and not args.sample:
            continue
        source = detect_source(sender, body)
        if source:
            stats["emails"] += 1
            for job in parse_alert(body, source):
                score = score_job(job.title, job.company, job.location, job.card_text, job.experience, profile)
                stats["new_jobs"] += store.add_job(job, score, seen_on)
        store.mark_processed(msg_id)
    store.commit()

    # Market sample (Adzuna, Greenhouse): once a day, so the free Adzuna quota lasts.
    stats["market_jobs"] = 0
    market_key = f"market:{date.today().isoformat()}"
    if cfg.get("sources") and not args.sample and not args.no_market and not store.is_processed(market_key):
        market_jobs, complete = fetch_all(cfg["sources"], HERE)
        for job in market_jobs:
            score = score_job(job.title, job.company, job.location, job.card_text, job.experience, profile)
            stats["market_jobs"] += store.add_job(job, score, date.today().isoformat())
        if complete and not args.preview:
            store.mark_processed(market_key)
        store.commit()

    digest = cfg["digest"]
    jobs = store.unnotified(digest["min_score"], digest.get("min_score_by_source"))[: digest["top_n"]]
    demand, total, stats["basis"] = market_demand(store, cfg.get("market", {}))

    coach_html = None
    if args.coach:
        from coach import coach, markdown_to_html
        advice = coach(profile, jobs, demand, total, cfg["ai_coach"]["model"])
        coach_html = markdown_to_html(advice) if advice else None

    html = build_digest(jobs, demand, total, profile, coach_html, stats)
    out = HERE / "reports" / f"digest-{date.today().isoformat()}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"{stats['emails']} alert emails, {stats['new_jobs']} new jobs, {stats['market_jobs']} new market jobs, "
          f"{len(jobs)} in digest -> {out}")

    quiet_key = f"sent:{date.today().isoformat()}"  # at most one "nothing new" email a day
    if args.email and gmail is None:
        print("Skipping email in --sample mode.")
    elif args.email and jobs:
        subject = f"Job digest: {len(jobs)} matches ({sum(j['dream'] for j in jobs)} dream)"
        print(f"Digest emailed to {gmail.send_to_self(subject, html)}")
    elif args.email and not store.is_processed(quiet_key):
        below = len(store.unnotified(0))
        quiet = build_quiet(stats, below, demand, total)
        print(f"No new matches; confirmation emailed to {gmail.send_to_self('Job digest: no new matches today', quiet)}")
    if not args.sample and not args.preview:
        store.mark_notified([j["key"] for j in jobs])
        if args.email:
            store.mark_processed(quiet_key)
        store.commit()
    store.db.close()


def score_jd(args, cfg):
    text = Path(args.file).read_text(encoding="utf-8")
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    s = score_job(args.title or first, args.company or "", args.location or "", text, None, cfg["profile"])
    print(f"Score {s.total}/100 ({s.tier}) - {', '.join(s.reasons)}")
    print("You have:  " + (", ".join(s.matched) or "-"))
    print("Basic:     " + (", ".join(s.basic) or "-"))
    print("Gaps:      " + (", ".join(s.gaps) or "-"))
    for g in s.gaps + s.basic:
        if g in RESOURCE:
            print(f"  learn {g}: {RESOURCE[g][0]} - {RESOURCE[g][1]}")
    print("All skills found in the JD: " + ", ".join(extract_skills(text)))


def dump(args, cfg):
    from gmail_client import Gmail
    folder = HERE / "debug"
    folder.mkdir(exist_ok=True)
    for msg_id, sender, _, body in Gmail(HERE).alerts(cfg["gmail"]["query"], 10):
        source = detect_source(sender, body) or "unknown"
        (folder / f"{source}-{msg_id}.html").write_text(body, encoding="utf-8")
        print(f"{source:8} {len(parse_alert(body, source)) if source != 'unknown' else 0:3} jobs  {sender}")
    print(f"Saved to {folder}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--email", action="store_true", help="email the digest to yourself")
    r.add_argument("--coach", action="store_true", help="add Claude's advice (needs an Anthropic API key)")
    r.add_argument("--sample", action="store_true", help="use samples/ instead of Gmail")
    r.add_argument("--preview", action="store_true", help="build the digest but don't mark jobs as sent")
    r.add_argument("--no-market", action="store_true", help="skip the Adzuna/Greenhouse market fetch")
    j = sub.add_parser("score-jd")
    j.add_argument("file")
    j.add_argument("--title")
    j.add_argument("--company")
    j.add_argument("--location")
    sub.add_parser("dump")
    args = p.parse_args()
    cfg = load_config()
    socket.setdefaulttimeout(60)  # a stalled connection must raise, never hang a scheduled run for days
    try:
        {"run": run, "score-jd": score_jd, "dump": dump}[args.cmd](args, cfg)
    except SignInRequired as e:
        print(f"SIGN-IN NEEDED: {e}")
        sys.exit(EXIT_SIGN_IN)  # the launcher doesn't retry this and shows an alert


if __name__ == "__main__":
    main()
