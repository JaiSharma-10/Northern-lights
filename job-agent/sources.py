"""Job sources with legitimate access, beyond the alert emails.

- Adzuna: a job-search API (free key from developer.adzuna.com). Descriptions are short snippets.
- Greenhouse: public job-board JSON that companies publish themselves. No key, full descriptions.

Neither site is scraped. Both are documented, public interfaces.
"""
import html
import os
import re
from pathlib import Path

try:  # Use the Windows certificate store: company networks often re-sign HTTPS traffic.
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass
import requests
from bs4 import BeautifulSoup

from parsers import Job

HEADERS = {"User-Agent": "job-agent-personal/1.0"}
EXP_RANGE = re.compile(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*\+?\s*(?:years|yrs)", re.I)
EXP_PLUS = re.compile(r"(\d{1,2})\s*\+\s*(?:years|yrs)|(?:minimum|at least|min\.?)\s*(?:of\s*)?(\d{1,2})\s*(?:years|yrs)",
                      re.I)


class SourceError(Exception):
    """A source failed in a way worth telling the user about (bad key, blocked, down)."""


def parse_years(text: str) -> tuple[int, int] | None:
    """Years of experience asked for in free text: '5-9 years' -> (5, 9); '5+ years' -> (5, 20)."""
    m = EXP_RANGE.search(text or "")
    if m and int(m.group(1)) <= int(m.group(2)):
        return int(m.group(1)), int(m.group(2))
    m = EXP_PLUS.search(text or "")
    if m:
        low = int(m.group(1) or m.group(2))
        return low, 20
    return None


def credential(name: str, folder: Path) -> str:
    """A secret from the environment, or from a `.env` file (KEY=VALUE lines) in the project folder."""
    if os.environ.get(name):
        return os.environ[name]
    env_file = folder / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key.strip() == name:
                return value.strip().strip('"').strip("'")
    return ""


def _wanted(title: str, location: str, cfg: dict) -> bool:
    t, loc = title.lower(), (location or "").lower()
    return (any(k in t for k in cfg["title_keywords"])
            and any(k in t for k in ("engineer", "developer", "architect", "etl", "dbt"))
            and (not cfg.get("locations") or any(p in loc for p in cfg["locations"])))


def _plain(markup: str, sep: str = "\n") -> str:
    return BeautifulSoup(html.unescape(markup or ""), "html.parser").get_text(sep, strip=True)


def _inline(markup: str) -> str:
    """One line of text: Adzuna wraps matched search words in tags like <strong>, which must not split words."""
    return " ".join(BeautifulSoup(html.unescape(markup or ""), "html.parser").get_text(" ").split())


def fetch_adzuna(cfg: dict, shared: dict, app_id: str, app_key: str, get=None) -> list[Job]:
    get = get or requests.get  # looked up per call so tests can swap it
    jobs, seen = [], set()
    country = cfg.get("country", "in")
    for query in cfg["queries"]:
        for page in range(1, cfg.get("pages", 2) + 1):
            r = get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", headers=HEADERS, timeout=30,
                    params={"app_id": app_id, "app_key": app_key, "what": query, "results_per_page": 50,
                            "max_days_old": cfg.get("max_days_old", 14), "sort_by": "date",
                            "content-type": "application/json"})
            if r.status_code in (401, 403):
                raise SourceError("Adzuna rejected the app id / key. Check ADZUNA_APP_ID and ADZUNA_APP_KEY.")
            if r.status_code == 404:
                raise SourceError(f"Adzuna has no search for country code '{country}'. Check sources.adzuna.country.")
            r.raise_for_status()
            results = r.json().get("results", [])
            for item in results:
                title = _inline(item.get("title", ""))
                location = (item.get("location") or {}).get("display_name", "")
                job_id = str(item.get("id", ""))
                if not job_id or job_id in seen or not _wanted(title, location or "india", {**shared, **cfg}):
                    continue
                seen.add(job_id)
                company = (item.get("company") or {}).get("display_name", "")
                description = _inline(item.get("description", ""))
                jobs.append(Job("adzuna", job_id, title, item.get("redirect_url", ""), company, location,
                                parse_years(description), f"{title} | {company} | {location} | {description}"[:4000]))
            if len(results) < 50:
                break
    return jobs


def fetch_greenhouse(cfg: dict, shared: dict, get=None, warn=print) -> list[Job]:
    get = get or requests.get
    jobs = []
    for board in cfg["boards"]:
        r = get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", headers=HEADERS, timeout=60,
                params={"content": "true"})
        if r.status_code == 404:
            warn(f"Greenhouse board '{board}' not found; remove it from sources.greenhouse.boards.")
            continue
        r.raise_for_status()
        for item in r.json().get("jobs", []):
            title = item.get("title", "")
            location = (item.get("location") or {}).get("name", "")
            if not _wanted(title, location, {**shared, **cfg}):
                continue
            text = _plain(item.get("content", ""))
            jobs.append(Job("greenhouse", f"{board}-{item['id']}", title, item.get("absolute_url", ""),
                            board.replace("-", " ").title(), location, parse_years(text), text[:4000]))
    return jobs


def fetch_all(cfg: dict, folder: Path, warn=print) -> tuple[list[Job], bool]:
    """Fetch every enabled source; returns (jobs, complete).

    A failing source is reported and skipped, never fatal, and what the others returned is kept.
    `complete` is False after a temporary network problem, so the caller can try again later today.
    A missing key or a rejected key is not temporary: it is reported every run but doesn't block.
    """
    shared = {"title_keywords": cfg["title_keywords"], "locations": cfg.get("locations", [])}
    jobs, complete = [], True

    def guarded(name, fn):
        nonlocal complete
        try:
            return fn()
        except SourceError as e:
            warn(f"{name} skipped: {e}")
        except requests.RequestException as e:
            warn(f"{name} failed ({type(e).__name__}); will try again on the next run.")
            complete = False
        return []

    adz = cfg.get("adzuna", {})
    if adz.get("enabled"):
        app_id, app_key = credential("ADZUNA_APP_ID", folder), credential("ADZUNA_APP_KEY", folder)
        if app_id and app_key:
            jobs += guarded("Adzuna", lambda: fetch_adzuna(adz, shared, app_id, app_key))
        else:
            warn("Adzuna skipped: set ADZUNA_APP_ID and ADZUNA_APP_KEY (README, 'Market data').")
    gh = cfg.get("greenhouse", {})
    if gh.get("enabled"):
        jobs += guarded("Greenhouse", lambda: fetch_greenhouse(gh, shared, warn=warn))
    return jobs, complete
