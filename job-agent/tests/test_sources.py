"""Offline tests for Adzuna/Greenhouse sources, market demand and the gaps report (no network)."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sources  # noqa: E402
from agent import market_demand  # noqa: E402
from parsers import Job  # noqa: E402
from report import build_digest  # noqa: E402
from scoring import score_job  # noqa: E402
from store import Store  # noqa: E402

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PROFILE = CFG["profile"]
SHARED = {"title_keywords": CFG["sources"]["title_keywords"], "locations": CFG["sources"]["locations"]}


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class ParseYearsTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(sources.parse_years("Requires 5-9 years of experience"), (5, 9))
        self.assertEqual(sources.parse_years("6 to 10 yrs"), (6, 10))
        self.assertEqual(sources.parse_years("5+ years in data engineering"), (5, 20))
        self.assertEqual(sources.parse_years("at least 4 years"), (4, 20))
        self.assertIsNone(sources.parse_years("Strong SQL skills"))


class AdzunaTests(unittest.TestCase):
    CONF = {"country": "in", "queries": ["data engineer"], "pages": 2, "max_days_old": 14}

    def item(self, job_id, title="Senior <strong>Data Engineer</strong>", loc="Bengaluru, Karnataka"):
        return {"id": job_id, "title": title, "company": {"display_name": "Acme"}, "location": {"display_name": loc},
                "description": "Build Snowflake and dbt pipelines. 5-8 years experience.", "redirect_url": f"https://x/{job_id}"}

    def test_maps_and_filters(self):
        results = [self.item("1"), self.item("1"), self.item("2", title="Sales Manager"),
                   self.item("3", loc="Berlin, Germany"), self.item("4", title="Data Analyst")]
        jobs = sources.fetch_adzuna(self.CONF, SHARED, "id", "key", get=lambda *a, **k: FakeResponse({"results": results}))
        self.assertEqual([j.job_id for j in jobs], ["1"])  # dupes, non-engineering, non-India and analyst dropped
        job = jobs[0]
        self.assertEqual((job.source, job.title, job.company), ("adzuna", "Senior Data Engineer", "Acme"))  # tags stripped
        self.assertEqual(job.experience, (5, 8))
        self.assertIn("Snowflake", job.card_text)

    def test_bad_key_is_a_clear_error(self):
        with self.assertRaises(sources.SourceError):
            sources.fetch_adzuna(self.CONF, SHARED, "id", "bad", get=lambda *a, **k: FakeResponse({}, 401))

    def test_stops_paging_on_short_page(self):
        calls = []

        def get(url, **kwargs):
            calls.append(url)
            return FakeResponse({"results": [self.item("1")]})  # fewer than 50 results

        sources.fetch_adzuna(self.CONF, SHARED, "id", "key", get=get)
        self.assertEqual(len(calls), 1)


def greenhouse_board():
    return {"jobs": [
        {"id": 11, "title": "Senior Data Engineer", "location": {"name": "Bengaluru, India"},
         "absolute_url": "https://boards.greenhouse.io/acme/jobs/11",
         "content": "&lt;p&gt;Use &lt;b&gt;Spark&lt;/b&gt; and Airflow. 6+ years.&lt;/p&gt;"},
        {"id": 12, "title": "Data Engineer", "location": {"name": "San Francisco, CA"}, "absolute_url": "u", "content": ""},
        {"id": 13, "title": "Account Executive", "location": {"name": "Pune, India"}, "absolute_url": "u", "content": ""},
    ]}


class GreenhouseTests(unittest.TestCase):
    def test_filters_and_cleans_html(self):
        jobs = sources.fetch_greenhouse({"boards": ["acme-corp"]}, SHARED, get=lambda *a, **k: FakeResponse(greenhouse_board()))
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual((job.job_id, job.company, job.experience), ("acme-corp-11", "Acme Corp", (6, 20)))
        self.assertIn("Spark and Airflow", job.card_text.replace("\n", " "))
        self.assertNotIn("<p>", job.card_text)

    def test_unknown_board_is_reported_not_fatal(self):
        warnings = []
        jobs = sources.fetch_greenhouse({"boards": ["nope"]}, SHARED, get=lambda *a, **k: FakeResponse({}, 404),
                                        warn=warnings.append)
        self.assertEqual(jobs, [])
        self.assertIn("nope", warnings[0])


class FetchAllTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.orig_get = requests.get
        self.warnings = []

    def tearDown(self):
        requests.get = self.orig_get
        self.tmp.cleanup()

    def cfg(self, **over):
        c = {"title_keywords": SHARED["title_keywords"], "locations": SHARED["locations"],
             "adzuna": {"enabled": True, "country": "in", "queries": ["data engineer"], "pages": 1},
             "greenhouse": {"enabled": True, "boards": ["acme"]}}
        c.update(over)
        return c

    def test_missing_adzuna_key_still_runs_greenhouse(self):
        requests.get = lambda *a, **k: FakeResponse(greenhouse_board())
        os.environ.pop("ADZUNA_APP_ID", None)
        os.environ.pop("ADZUNA_APP_KEY", None)
        jobs, complete = sources.fetch_all(self.cfg(), self.folder, warn=self.warnings.append)
        self.assertEqual([j.source for j in jobs], ["greenhouse"])
        self.assertTrue(complete)  # a missing key is not a temporary failure
        self.assertTrue(any("ADZUNA_APP_ID" in w for w in self.warnings))

    def test_key_from_env_file(self):
        (self.folder / ".env").write_text('# secrets\nADZUNA_APP_ID=abc\nADZUNA_APP_KEY = "def"\n', encoding="utf-8")
        os.environ.pop("ADZUNA_APP_ID", None)
        os.environ.pop("ADZUNA_APP_KEY", None)
        self.assertEqual(sources.credential("ADZUNA_APP_ID", self.folder), "abc")
        self.assertEqual(sources.credential("ADZUNA_APP_KEY", self.folder), "def")

    def test_network_failure_keeps_other_source_and_reports_incomplete(self):
        (self.folder / ".env").write_text("ADZUNA_APP_ID=a\nADZUNA_APP_KEY=b\n", encoding="utf-8")
        os.environ.pop("ADZUNA_APP_ID", None)
        os.environ.pop("ADZUNA_APP_KEY", None)

        def get(url, **kwargs):
            if "adzuna" in url:
                raise requests.ConnectionError("no dns")
            return FakeResponse(greenhouse_board())

        requests.get = get
        jobs, complete = sources.fetch_all(self.cfg(), self.folder, warn=self.warnings.append)
        self.assertEqual([j.source for j in jobs], ["greenhouse"])  # the working source is kept
        self.assertFalse(complete)                                  # so the caller retries later today
        self.assertTrue(any("Adzuna failed" in w for w in self.warnings))

    def test_rejected_key_is_reported_but_not_retried_forever(self):
        (self.folder / ".env").write_text("ADZUNA_APP_ID=a\nADZUNA_APP_KEY=b\n", encoding="utf-8")
        os.environ.pop("ADZUNA_APP_ID", None)
        os.environ.pop("ADZUNA_APP_KEY", None)
        requests.get = lambda url, **k: FakeResponse({}, 401) if "adzuna" in url else FakeResponse(greenhouse_board())
        jobs, complete = sources.fetch_all(self.cfg(), self.folder, warn=self.warnings.append)
        self.assertTrue(complete)
        self.assertTrue(any("rejected" in w for w in self.warnings))


class StoreMarketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, store, source, job_id, text, exp=None):
        job = Job(source, job_id, "Data Engineer", f"https://x/{job_id}", "Acme", "Pune", exp, text)
        store.add_job(job, score_job(job.title, "Acme", "Pune", text, exp, PROFILE), date.today().isoformat())

    def test_old_database_is_migrated_and_backfilled(self):
        db = sqlite3.connect(self.path)
        db.executescript("""CREATE TABLE jobs (key TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT, location TEXT,
            url TEXT, experience TEXT, card_text TEXT, seen_on TEXT, score INTEGER, tier TEXT, matched TEXT, basic TEXT,
            gaps TEXT, reasons TEXT, dream INTEGER, notified INTEGER DEFAULT 0);
            INSERT INTO jobs (key, experience, seen_on) VALUES ('naukri:1', '[6, 10]', '2026-11-01'), ('naukri:2', 'null', '2026-11-01');""")
        db.commit()
        db.close()
        store = Store(self.path)
        rows = dict(store.db.execute("SELECT key, exp_min FROM jobs").fetchall())
        store.db.close()
        self.assertEqual(rows, {"naukri:1": 6, "naukri:2": None})

    def test_demand_filters_by_source_and_experience(self):
        store = Store(self.path)
        self.add(store, "naukri", "1", "Snowflake dbt")                 # alert job: excluded by sources filter
        self.add(store, "adzuna", "2", "Spark Kafka", exp=(5, 9))       # in range
        self.add(store, "adzuna", "3", "Spark", exp=(12, 20))           # too senior: excluded
        self.add(store, "adzuna", "4", "Spark Airflow")                 # no experience stated: kept
        store.commit()
        demand, total = store.skill_demand(30, ["adzuna"], (3, 10))
        share = {d["skill"]: d["jobs"] for d in demand}
        store.db.close()
        self.assertEqual(total, 2)
        self.assertEqual(share["Spark"], 2)
        self.assertNotIn("Snowflake", share)

    def test_market_demand_falls_back_to_alerts_when_sample_is_small(self):
        store = Store(self.path)
        self.add(store, "naukri", "1", "Snowflake")
        store.commit()
        demand, total, basis = market_demand(store, {"sources": ["adzuna"], "min_jobs": 30, "experience": [3, 10]})
        store.db.close()
        self.assertEqual(total, 1)
        self.assertIn("own alerts", basis)
        self.assertIn("skewed", basis)

    def test_market_demand_uses_market_sample_when_large_enough(self):
        store = Store(self.path)
        for i in range(5):
            self.add(store, "adzuna", str(i), "Spark Kafka", exp=(5, 9))
        store.commit()
        demand, total, basis = market_demand(store, {"sources": ["adzuna"], "min_jobs": 3, "experience": [3, 10]})
        store.db.close()
        self.assertEqual(total, 5)
        self.assertIn("adzuna", basis)
        self.assertIn("3-10 years", basis)


class GapsReportTests(unittest.TestCase):
    def test_gaps_ranked_by_demand_and_exclude_known_skills(self):
        demand = [{"skill": "Snowflake", "jobs": 50, "share": 0.5, "change": None},
                  {"skill": "Spark", "jobs": 30, "share": 0.3, "change": None},
                  {"skill": "Airflow", "jobs": 20, "share": 0.2, "change": None},
                  {"skill": "Kafka", "jobs": 10, "share": 0.1, "change": None}]
        html = build_digest([], demand, 100, PROFILE, None,
                            {"emails": 0, "new_jobs": 0, "basis": "100 jobs from adzuna <script>"})
        gaps = html.split("Your biggest skill gaps")[1].split("Skills in demand")[0]
        self.assertLess(gaps.index("Spark"), gaps.index("Airflow"))
        self.assertLess(gaps.index("Airflow"), gaps.index("Kafka"))
        self.assertNotIn("Snowflake", gaps)         # you already have it
        self.assertIn("basic", gaps)                # Airflow is a basic skill
        self.assertNotIn("<script>", html)          # the sample description is escaped
        self.assertIn("astronomer", gaps.lower())   # a learning link for Airflow


if __name__ == "__main__":
    unittest.main()
