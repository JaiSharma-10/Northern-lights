"""Pull job cards out of LinkedIn and Naukri job-alert email HTML.

Alert layouts change often, so instead of depending on exact markup this finds every
link that points at a job page, then climbs the HTML tree to the largest block that
still belongs to only that job (the "card") and reads its text.
"""
import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

JOB_LINK = {
    "linkedin": re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?\"]*?-)?(\d{6,})", re.I),
    "naukri": re.compile(r"naukri\.com/(?:jd/)?job-listings-[^?\"#]*?-(\d{6,})", re.I),
}
URL_EXPERIENCE = re.compile(r"-(\d{1,2})-to-(\d{1,2})-years", re.I)  # Naukri links: ...-6-to-11-years-<id>
GENERIC_LINK_TEXT = re.compile(r"^(view( job)?|apply( now)?|see (all )?jobs?|easy apply|save|more)$", re.I)
EXPERIENCE = re.compile(r"(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*(?:yrs|years)", re.I)
# No bare "india": company names like "First Citizens India" are not locations.
LOCATION_HINT = re.compile(
    r"bengaluru|bangalore|hyderabad|pune|chennai|mumbai|gurugram|gurgaon|noida|delhi|kolkata|"
    r"ahmedabad|kochi|coimbatore|jaipur|indore|remote|hybrid|on-site|work from", re.I)
# Card lines that are neither company nor location: ratings, review counts, salary, vacancies.
NOISE_LINE = re.compile(r"^\d(?:\.\d)?$|^\(?[\d,]+ reviews?\)?$|not disclosed|/month|lacs?|lpa|vacanc|"
                        r"urgent hiring|^apply", re.I)


@dataclass
class Job:
    source: str
    job_id: str
    title: str
    url: str
    company: str = ""
    location: str = ""
    experience: tuple[int, int] | None = None
    card_text: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.job_id}"


def detect_source(sender: str, html: str) -> str | None:
    s = (sender or "").lower()
    if "linkedin" in s:
        return "linkedin"
    if "naukri" in s:
        return "naukri"
    for source, rx in JOB_LINK.items():
        if rx.search(html or ""):
            return source
    return None


def _clean_url(href: str) -> str:
    parts = urlsplit(href)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def parse_alert(html: str, source: str) -> list[Job]:
    rx = JOB_LINK[source]
    soup = BeautifulSoup(html, "html.parser")
    anchors: dict[str, list] = {}
    for a in soup.find_all("a", href=True):
        m = rx.search(a["href"])
        if m:
            anchors.setdefault(m.group(1), []).append(a)

    jobs = []
    for job_id, links in anchors.items():
        # A link can wrap the whole card (title, company, location); its first line is the title.
        texts = [(a.get_text("\n", strip=True).split("\n") or [""])[0] for a in links]
        texts = [t for t in texts if t and not GENERIC_LINK_TEXT.match(t)]
        if not texts:
            continue
        # Alerts often link the job twice: title alone, and title+company+rating+location run together.
        title = min(texts, key=len)

        card = links[0]
        while card.parent is not None and card.parent.name not in ("body", "[document]"):
            ids = {m.group(1) for a in card.parent.find_all("a", href=True) if (m := rx.search(a["href"]))}
            if len(ids) > 1:
                break
            card = card.parent
        lines = [ln for ln in card.get_text("\n", strip=True).split("\n") if ln.strip()]
        card_text = " | ".join(lines)

        rest = [ln for ln in lines if ln != title and not GENERIC_LINK_TEXT.match(ln)]
        company, location = _company_location(rest)
        exp = EXPERIENCE.search(card_text) or URL_EXPERIENCE.search(links[0]["href"])
        jobs.append(Job(
            source=source, job_id=job_id, title=title, url=_clean_url(links[0]["href"]),
            company=company, location=location, experience=_years(exp), card_text=card_text[:1500],
        ))
    if not jobs and source == "naukri":
        jobs = _parse_naukri_text(soup)
    return jobs


def _company_location(lines: list[str]) -> tuple[str, str]:
    dotted = next((ln for ln in lines if " · " in ln), None)
    if dotted:  # LinkedIn style "Company · City, State" is unambiguous
        company, _, location = (p.strip() for p in dotted.partition(" · "))
        return company, location
    company, location = "", ""
    for ln in lines:
        if NOISE_LINE.search(ln) or EXPERIENCE.search(ln):
            continue
        elif not location and LOCATION_HINT.search(ln) and len(ln) < 80:
            location = ln
        elif not company and len(ln) < 60:
            company = ln
    return company, location


def _years(match) -> tuple[int, int] | None:
    return (int(match.group(1)), int(match.group(2))) if match else None


def _text_job(title: str, company: str, block: list[str], url: str, extra_text: str = "") -> Job:
    _, location = _company_location([ln for ln in block if ln not in (title, company)])
    card_text = " | ".join(block) + (" | " + extra_text if extra_text else "")
    job_id = hashlib.sha1(f"{title.lower()}|{company.lower()}".encode()).hexdigest()[:12]
    return Job("naukri", job_id, title, url, company, location,
               _years(EXPERIENCE.search(card_text)), card_text[:4000])


def _parse_naukri_text(soup) -> list[Job]:
    """Naukri emails whose links are trackers: recruiter invites and "jobs in top companies" lists."""
    lines = [ln.strip() for ln in soup.get_text("\n", strip=True).split("\n")]
    lines = [ln for ln in lines if ln and ln.strip("͏ ")]  # drop invisible preheader padding
    # One "Apply" link per job, in the same order as the job blocks.
    apply_links = [a["href"] for a in soup.find_all("a", href=True)
                   if re.match(r"^apply( now)?$", a.get_text(" ", strip=True), re.I)]

    # Recruiter invite: "<name>, you're invited to apply to this job", company (or "Hiring for X"),
    # rating, optional "Posted by <agency>", title, location, years, ..., then the full JD.
    start = next((i for i, ln in enumerate(lines) if "invited to apply" in ln.lower()), None)
    if start is not None:
        end = next((i for i in range(start, len(lines)) if lines[i].lower().startswith("apply")), len(lines))
        block = [ln for ln in lines[start + 1:end] if not NOISE_LINE.search(ln)]
        company = re.sub(r"^hiring for\s+", "", block[0], flags=re.I) if block else ""
        rest = [ln for ln in block[1:] if not ln.lower().startswith("posted by")]
        if company and rest:
            jd = " ".join(lines[end + 1:end + 120])
            return [_text_job(rest[0], company, block, apply_links[0] if apply_links else "", jd)]
        return []

    # Listing: blocks of title, company, rating, location, salary... each ending in "Apply".
    start = next((i + 1 for i, ln in enumerate(lines) if re.match(r"^(explore|jobs (for|matching))", ln, re.I)), None)
    if start is None:
        return []
    jobs, block = [], []
    for ln in lines[start:]:
        if re.match(r"^apply( now)?$", ln, re.I):
            clean = [b for b in block if not NOISE_LINE.search(b)]
            if len(clean) >= 2:
                url = apply_links[len(jobs)] if len(jobs) < len(apply_links) else ""
                jobs.append(_text_job(clean[0], clean[1], block, url))
            block = []
        else:
            block.append(ln)
    return jobs
