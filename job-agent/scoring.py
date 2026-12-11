"""Score a job (0-100) against the profile in config.json."""
from dataclasses import dataclass

from skills import extract_skills


@dataclass
class Score:
    total: int
    matched: list[str]
    basic: list[str]
    gaps: list[str]
    reasons: list[str]
    dream: bool

    @property
    def tier(self) -> str:
        return "Strong" if self.total >= 70 else "Good" if self.total >= 50 else "Low"


def score_job(title: str, company: str, location: str, text: str,
              experience: tuple[int, int] | None, profile: dict) -> Score:
    t, loc = title.lower(), (location or "").lower()
    mine = {s.lower() for s in profile["my_skills"]}
    basic = {s.lower() for s in profile.get("basic_skills", [])}
    reasons, points = [], 0

    if any(k in t for k in profile["exclude_title_keywords"]):
        reasons.append("excluded title keyword")
        points -= 40
    if any(k in t for k in ("senior", "sr.", "sr ", "lead", "staff", "principal")) and "engineer" in t:
        points += 30
        reasons.append("senior title")
    elif any(k in t for k in profile["target_titles"]):
        points += 20
        reasons.append("target title")

    if company:  # "Databricks" the employer is not "Databricks" the skill: drop the company's own card line
        text = " | ".join(seg for seg in text.split(" | ")
                          if seg.strip() != company and not seg.startswith(f"{company} ·"))
    skills = extract_skills(f"{title} {text}")
    matched = [s for s in skills if s.lower() in mine]
    known_basic = [s for s in skills if s.lower() in basic]
    gaps = [s for s in skills if s.lower() not in mine | basic]
    points += min(40, 8 * len(matched) + 4 * len(known_basic))
    if matched:
        reasons.append(f"{len(matched)} matching skills")

    if not loc or any(p in loc for p in profile["preferred_locations"]):
        points += 15 if loc else 5
        if loc:
            reasons.append("preferred location")

    years = profile["years_experience"]
    if experience:
        lo, hi = experience
        if lo <= years <= hi:
            points += 10
            reasons.append(f"{lo}-{hi} yrs fits")
        elif lo > years + 3:
            points -= 10
            reasons.append(f"needs {lo}+ yrs")

    dream = any(d.lower() in (company or "").lower() for d in profile.get("dream_companies", []) if d)
    if dream:
        points += 15
        reasons.append("dream company")

    return Score(max(0, min(100, points)), matched, known_basic, gaps, reasons, dream)
