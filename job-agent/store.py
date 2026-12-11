"""SQLite storage: jobs seen, which emails were processed, and skill mentions over time."""
import json
import sqlite3
from datetime import date, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    key TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT, location TEXT, url TEXT,
    experience TEXT, card_text TEXT, seen_on TEXT, score INTEGER, tier TEXT,
    matched TEXT, basic TEXT, gaps TEXT, reasons TEXT, dream INTEGER, notified INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS processed_messages (msg_id TEXT PRIMARY KEY, processed_on TEXT);
CREATE TABLE IF NOT EXISTS skill_mentions (job_key TEXT, skill TEXT, seen_on TEXT,
    PRIMARY KEY (job_key, skill));
"""


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._migrate()

    def _migrate(self):
        """Older databases lack `exp_min` (lower bound of the years asked for): add it and backfill."""
        if "exp_min" in {r["name"] for r in self.db.execute("PRAGMA table_info(jobs)")}:
            return
        self.db.execute("ALTER TABLE jobs ADD COLUMN exp_min INTEGER")
        for row in self.db.execute("SELECT key, experience FROM jobs").fetchall():
            exp = json.loads(row["experience"] or "null")
            if exp:
                self.db.execute("UPDATE jobs SET exp_min=? WHERE key=?", (exp[0], row["key"]))
        self.db.commit()

    def is_processed(self, msg_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM processed_messages WHERE msg_id=?", (msg_id,)).fetchone() is not None

    def mark_processed(self, msg_id: str):
        self.db.execute("INSERT OR IGNORE INTO processed_messages VALUES (?, ?)", (msg_id, date.today().isoformat()))

    def add_job(self, job, score, seen_on: str) -> bool:
        """Insert a job; returns False if it was already stored (same job from another alert)."""
        cur = self.db.execute(
            "INSERT OR IGNORE INTO jobs (key, source, title, company, location, url, experience, card_text,"
            " seen_on, score, tier, matched, basic, gaps, reasons, dream, exp_min)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (job.key, job.source, job.title, job.company, job.location, job.url,
             json.dumps(job.experience), job.card_text, seen_on, score.total, score.tier,
             json.dumps(score.matched), json.dumps(score.basic), json.dumps(score.gaps),
             json.dumps(score.reasons), int(score.dream), job.experience[0] if job.experience else None))
        if cur.rowcount:
            self.db.executemany("INSERT OR IGNORE INTO skill_mentions VALUES (?,?,?)",
                                [(job.key, s, seen_on) for s in score.matched + score.basic + score.gaps])
        return bool(cur.rowcount)

    def commit(self):
        self.db.commit()

    def unnotified(self, min_score: int, by_source: dict[str, int] | None = None) -> list[sqlite3.Row]:
        """Jobs not yet sent that clear the threshold; `by_source` overrides it per source."""
        by_source = by_source or {}
        rows = self.db.execute(
            "SELECT * FROM jobs WHERE notified=0 ORDER BY dream DESC, score DESC").fetchall()
        return [r for r in rows if r["dream"] or r["score"] >= by_source.get(r["source"], min_score)]

    def mark_notified(self, keys: list[str]):
        self.db.executemany("UPDATE jobs SET notified=1 WHERE key=?", [(k,) for k in keys])

    def skill_demand(self, days: int = 30, sources: list[str] | None = None,
                     exp_range: tuple[int, int] | None = None) -> tuple[list[dict], int]:
        """Share of jobs mentioning each skill in the last `days`, vs the period before it.

        `sources` limits the sample to those job sources; `exp_range` keeps jobs whose minimum years of
        experience falls in it (jobs that state no experience are kept).
        """
        today = date.today()
        cut, prev_cut = (today - timedelta(days=days)).isoformat(), (today - timedelta(days=2 * days)).isoformat()

        def period(lo, hi):
            where, params = "j.seen_on>? AND j.seen_on<=?", [lo, hi]
            if sources:
                where += f" AND j.source IN ({','.join('?' * len(sources))})"
                params += list(sources)
            if exp_range:
                where += " AND (j.exp_min IS NULL OR j.exp_min BETWEEN ? AND ?)"
                params += list(exp_range)
            total = self.db.execute(f"SELECT COUNT(*) FROM jobs j WHERE {where}", params).fetchone()[0]
            rows = self.db.execute("SELECT sm.skill, COUNT(*) n FROM skill_mentions sm JOIN jobs j ON j.key=sm.job_key "
                                   f"WHERE {where} GROUP BY sm.skill", params).fetchall()
            return total, {r["skill"]: r["n"] for r in rows}

        total, now = period(cut, today.isoformat())
        prev_total, prev = period(prev_cut, cut)
        out = []
        for skill, n in sorted(now.items(), key=lambda kv: -kv[1]):
            share = n / total if total else 0
            prev_share = prev.get(skill, 0) / prev_total if prev_total else None
            out.append({"skill": skill, "jobs": n, "share": share,
                        "change": None if prev_share is None else share - prev_share})
        return out, total
