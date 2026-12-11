"""Offline tests: python -m unittest discover tests (run from the job-agent folder)."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coach import markdown_to_html  # noqa: E402
from parsers import Job, detect_source, parse_alert  # noqa: E402
from report import build_digest  # noqa: E402
from scoring import score_job  # noqa: E402
from skills import extract_skills  # noqa: E402
from store import Store  # noqa: E402

PROFILE = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["profile"]
SAMPLES = ROOT / "samples"


def sample(name):
    return (SAMPLES / name).read_text(encoding="utf-8")


class ParserTests(unittest.TestCase):
    def test_linkedin_cards(self):
        jobs = parse_alert(sample("linkedin-alert.html"), "linkedin")
        self.assertEqual(len(jobs), 4)  # "See all jobs" search link is not a job
        first = jobs[0]
        self.assertEqual(first.title, "Senior Data Engineer - Snowflake & dbt")  # not "View job"
        self.assertEqual(first.company, "Northwind Analytics")
        self.assertIn("Bengaluru", first.location)
        self.assertEqual(first.url, "https://www.linkedin.com/comm/jobs/view/4012345678/")  # tracking stripped

    def test_naukri_cards(self):
        jobs = {j.title: j for j in parse_alert(sample("naukri-alert.html"), "naukri")}
        self.assertEqual(len(jobs), 4)
        sde = jobs["Senior Data Engineer"]
        self.assertEqual(sde.company, "Adventure Works")
        self.assertEqual(sde.experience, (5, 9))
        self.assertIn("Kafka", sde.card_text)

    def test_detect_source(self):
        self.assertEqual(detect_source("LinkedIn <jobalerts-noreply@linkedin.com>", ""), "linkedin")
        self.assertEqual(detect_source("Naukri <info@naukri.com>", ""), "naukri")
        self.assertEqual(detect_source("someone@example.com", sample("naukri-alert.html")), "naukri")
        self.assertIsNone(detect_source("newsletter@example.com", "<p>hello</p>"))

    def test_naukri_jd_links_and_two_links_per_job(self):
        # Real alerts (Nov 2026) link /jd/job-listings-... twice: title alone, and title+company+rating+location.
        url = "https://www.naukri.com/jd/job-listings-data-engineer-acme-bengaluru-5-to-10-years-271026020874?src=x"
        html = (f'<div><a href="{url}">Data Engineer II<br>Acme Corp India<br>4.0<br>Bengaluru</a>'
                f'<a href="{url}">Data Engineer II</a></div>')
        [job] = parse_alert(html, "naukri")
        self.assertEqual(job.title, "Data Engineer II")
        self.assertEqual(job.company, "Acme Corp India")  # "India" in a company name is not a location
        self.assertEqual(job.location, "Bengaluru")
        self.assertEqual(job.experience, (5, 10))  # read from the link when the card has no years

    def test_linkedin_link_wraps_whole_card(self):
        # jobs-noreply@linkedin.com "jobs you may be interested in": one link holds title and "Company · City".
        html = ('<a href="https://www.linkedin.com/comm/jobs/view/4475194182/?refId=x">'
                "<p>Snowflake Developer</p><p>Infosys · Noida</p></a>")
        [job] = parse_alert(html, "linkedin")
        self.assertEqual((job.title, job.company, job.location), ("Snowflake Developer", "Infosys", "Noida"))

    def test_naukri_recruiter_invite(self):
        html = ("<p>Jaivardhan, you're invited to apply to this job</p><p>Hiring for Contoso</p><p>3.1</p>"
                "<p>(120 Reviews)</p><p>Posted by Agency X</p><p>Senior Data Engineer</p><p>Pune</p>"
                "<p>6 - 10 years</p><p>Not Disclosed</p><p>Snowflake, dbt, Kafka</p>"
                '<a href="https://my.naukri.com/AL/x?y=1">Apply now</a><p>Job description</p><p>Use Airflow.</p>')
        [job] = parse_alert(html, "naukri")
        self.assertEqual((job.title, job.company, job.location), ("Senior Data Engineer", "Contoso", "Pune"))
        self.assertEqual(job.experience, (6, 10))
        self.assertIn("Airflow", job.card_text)  # full JD is kept for skill tracking

    def test_naukri_top_companies_list(self):
        html = ("<p>Explore these jobs by top companies</p>"
                "<p>Data Engineer</p><p>Fabrikam</p><p>3.8</p><p>Hybrid - Pune</p><p>Not disclosed</p>"
                '<a href="https://tr.naukri.com?data=1">Apply</a>'
                "<p>Sql Developer</p><p>Litware</p><p>3.4</p><p>Remote</p>"
                '<a href="https://tr.naukri.com?data=2">Apply</a>')
        jobs = parse_alert(html, "naukri")
        self.assertEqual([(j.title, j.company) for j in jobs], [("Data Engineer", "Fabrikam"), ("Sql Developer", "Litware")])
        self.assertEqual([j.url for j in jobs], ["https://tr.naukri.com?data=1", "https://tr.naukri.com?data=2"])
        self.assertNotEqual(jobs[0].job_id, jobs[1].job_id)

    def test_email_without_jobs(self):
        self.assertEqual(parse_alert("<html><body>No jobs today</body></html>", "linkedin"), [])


class SkillTests(unittest.TestCase):
    def test_false_positives(self):
        self.assertNotIn("SQL", extract_skills("Experience with NoSQL stores"))
        self.assertNotIn("Java", extract_skills("JavaScript front end"))

    def test_synonyms(self):
        found = extract_skills("PySpark, Streams and Tasks, GitHub Actions, star schema")
        for skill in ("Spark", "Streams/Tasks", "CI/CD", "Git", "Data Modeling"):
            self.assertIn(skill, found)


class ScoringTests(unittest.TestCase):
    def test_strong_match(self):
        s = score_job("Senior Data Engineer", "Acme", "Bengaluru", "Snowflake, dbt, SQL, Python", (5, 9), PROFILE)
        self.assertGreaterEqual(s.total, 70)
        self.assertEqual(s.tier, "Strong")

    def test_excluded_title(self):
        s = score_job("Data Analyst Intern", "Acme", "Mumbai", "SQL", None, PROFILE)
        self.assertLess(s.total, 50)

    def test_company_name_is_not_a_skill(self):
        s = score_job("Data Engineer", "Databricks", "Bengaluru", "Databricks | Bengaluru", None, PROFILE)
        self.assertNotIn("Databricks", s.matched)
        linkedin = score_job("Data Engineer", "Databricks", "Pune", "Databricks · Pune, India", None, PROFILE)
        self.assertNotIn("Databricks", linkedin.matched)

    def test_company_named_like_a_skill_keeps_skills(self):
        s = score_job("Data Engineer", "Snowflake", "Pune", "Snowflake | Pune | Snowflake, Python", None, PROFILE)
        self.assertIn("Snowflake", s.matched)
        self.assertIn("Python", s.matched)

    def test_too_senior(self):
        junior_fit = score_job("Data Engineer", "A", "Pune", "Snowflake", (5, 8), PROFILE).total
        too_senior = score_job("Data Engineer", "A", "Pune", "Snowflake", (12, 16), PROFILE).total
        self.assertLess(too_senior, junior_fit)

    def test_basic_and_gaps(self):
        s = score_job("Data Engineer", "A", "Pune", "Airflow, Kafka", None, PROFILE)
        self.assertIn("Airflow", s.basic)
        self.assertIn("Kafka", s.gaps)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def _add(self, job_id, text):
        job = Job("naukri", job_id, "Senior Data Engineer", f"https://x/{job_id}", "Acme", "Pune", None, text)
        score = score_job(job.title, job.company, job.location, text, None, PROFILE)
        return self.store.add_job(job, score, date.today().isoformat())

    def test_duplicate_job_stored_once(self):
        self.assertTrue(self._add("111111", "Snowflake"))
        self.assertFalse(self._add("111111", "Snowflake"))

    def test_skill_demand_share(self):
        self._add("111111", "Snowflake, Kafka")
        self._add("222222", "Snowflake")
        self.store.commit()
        demand, total = self.store.skill_demand(30)
        share = {d["skill"]: d["share"] for d in demand}
        self.assertEqual(total, 2)
        self.assertEqual(share["Snowflake"], 1.0)
        self.assertEqual(share["Kafka"], 0.5)

    def test_threshold_per_source(self):
        for source, job_id in (("linkedin", "333333"), ("naukri", "444444")):
            job = Job(source, job_id, "Data Engineer", f"https://x/{job_id}", "Acme", "Noida", None, "")
            score = score_job(job.title, job.company, job.location, "", None, PROFILE)  # 35: no skills listed
            self.store.add_job(job, score, date.today().isoformat())
        self.store.commit()
        sources = [r["source"] for r in self.store.unnotified(50, {"linkedin": 35})]
        self.assertEqual(sources, ["linkedin"])

    def test_notify_once(self):
        self._add("111111", "Snowflake, dbt, SQL, Python")
        self.store.commit()
        jobs = self.store.unnotified(50)
        self.assertEqual(len(jobs), 1)
        self.store.mark_notified([j["key"] for j in jobs])
        self.assertEqual(self.store.unnotified(50), [])


class QuietDayEmailTests(unittest.TestCase):
    """run --email with a fake Gmail: digest when there are jobs, one short note a day when there aren't."""

    def setUp(self):
        import agent
        import gmail_client
        self.agent, self.gmail_client = agent, gmail_client
        self.tmp = tempfile.TemporaryDirectory()
        (Path(self.tmp.name) / "config.json").write_text((ROOT / "config.json").read_text(encoding="utf-8"))
        self.old_here, self.old_gmail = agent.HERE, gmail_client.Gmail
        agent.HERE = Path(self.tmp.name)
        self.sent, self.alerts = [], []
        outer = self

        class FakeGmail:
            def __init__(self, folder):
                pass

            def alerts(self, query, limit):
                return iter(outer.alerts)

            def send_to_self(self, subject, html):
                outer.sent.append(subject)
                return "me@example.com"

        gmail_client.Gmail = FakeGmail

    def tearDown(self):
        self.agent.HERE, self.gmail_client.Gmail = self.old_here, self.old_gmail
        self.tmp.cleanup()

    def _run(self):
        import argparse
        import contextlib
        import io
        args = argparse.Namespace(email=True, coach=False, sample=False, preview=False, no_market=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.agent.run(args, self.agent.load_config())

    def test_quiet_note_sent_once_per_day(self):
        self._run()
        self._run()
        self.assertEqual(self.sent, ["Job digest: no new matches today"])

    def test_digest_sent_when_jobs_and_no_quiet_note_after(self):
        self.alerts = [("m1", "naukrialerts@naukri.com", date.today().isoformat(), sample("naukri-alert.html"))]
        self._run()
        self._run()  # nothing new, but a digest already went out today
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0].startswith("Job digest: ") and "matches" in self.sent[0])

    def test_quiet_html_is_escaped(self):
        from report import build_quiet
        html = build_quiet({"emails": 2, "new_jobs": 0}, 3,
                           [{"skill": "<b>x</b>", "share": 0.5, "jobs": 1, "change": None}], 2)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("2 Naukri/LinkedIn emails", html)


class SignInExpiredTests(unittest.TestCase):
    """Expired Google login in a scheduled run: fail at once with exit code 2, never wait for a browser."""

    def test_unattended_expired_login_raises_instead_of_opening_a_browser(self):
        import gmail_client
        from google.auth.exceptions import RefreshError

        class ExpiredCreds:
            valid, expired, refresh_token = False, True, "r"

            def refresh(self, request):
                raise RefreshError("invalid_grant: Token has been expired or revoked.")

        class NoBrowser:
            @staticmethod
            def from_client_secrets_file(*a, **k):
                raise AssertionError("must not open a browser when unattended")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "token.json").write_text("{}")
            old_load, old_flow = gmail_client.Credentials.from_authorized_user_file, gmail_client.InstalledAppFlow
            gmail_client.Credentials.from_authorized_user_file = staticmethod(lambda *a, **k: ExpiredCreds())
            gmail_client.InstalledAppFlow = NoBrowser
            try:
                with self.assertRaises(gmail_client.SignInRequired):
                    gmail_client.Gmail(Path(tmp), interactive=False)
            finally:
                gmail_client.Credentials.from_authorized_user_file, gmail_client.InstalledAppFlow = old_load, old_flow

    def test_unattended_flag_from_the_launcher_disables_the_browser(self):
        import os
        import gmail_client
        from google.auth.exceptions import RefreshError

        class ExpiredCreds:
            valid, expired, refresh_token = False, True, "r"

            def refresh(self, request):
                raise RefreshError("invalid_grant")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "token.json").write_text("{}")
            old = gmail_client.Credentials.from_authorized_user_file
            gmail_client.Credentials.from_authorized_user_file = staticmethod(lambda *a, **k: ExpiredCreds())
            os.environ["JOBAGENT_UNATTENDED"] = "1"
            try:
                with self.assertRaises(gmail_client.SignInRequired):
                    gmail_client.Gmail(Path(tmp))  # no explicit `interactive`: the env var decides
            finally:
                os.environ.pop("JOBAGENT_UNATTENDED", None)
                gmail_client.Credentials.from_authorized_user_file = old

    def test_launcher_sets_the_unattended_flag(self):
        self.assertIn("set JOBAGENT_UNATTENDED=1", (ROOT / "run_scheduled.cmd").read_text(encoding="utf-8"))

    def test_agent_exits_with_code_2(self):
        import agent
        import gmail_client

        class Expired:
            def __init__(self, folder):
                raise gmail_client.SignInRequired("expired")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "config.json").write_text((ROOT / "config.json").read_text(encoding="utf-8"))
            old = (agent.HERE, gmail_client.Gmail, sys.argv)
            agent.HERE, gmail_client.Gmail, sys.argv = Path(tmp), Expired, ["agent.py", "run", "--email", "--no-market"]
            try:
                import contextlib
                import io
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as caught:
                    agent.main()
            finally:
                agent.HERE, gmail_client.Gmail, sys.argv = old
            self.assertEqual(caught.exception.code, 2)

    @unittest.skipUnless(sys.platform == "win32", "launcher is a Windows batch file")
    def test_launcher_does_not_retry_sign_in_but_does_retry_other_failures(self):
        import os
        import subprocess
        for fake_code, expected_attempts in ((2, 1), (1, 5)):
            with tempfile.TemporaryDirectory() as tmp:
                shutil_copy = (ROOT / "run_scheduled.cmd").read_text(encoding="utf-8")
                (Path(tmp) / "run_scheduled.cmd").write_text(shutil_copy)
                (Path(tmp) / "fake.cmd").write_text(f"@echo off\nexit /b {fake_code}\n")
                env = dict(os.environ, JOBAGENT_PY=str(Path(tmp) / "fake.cmd"), RETRY_WAIT="1")
                result = subprocess.run(["cmd", "/c", str(Path(tmp) / "run_scheduled.cmd")], env=env, timeout=60)
                log = (Path(tmp) / "scheduled.log").read_text()
                self.assertEqual(result.returncode, fake_code)
                self.assertEqual(log.count("attempt"), expected_attempts, f"code {fake_code}:\n{log}")


class OutputSafetyTests(unittest.TestCase):
    def test_coach_markdown_is_escaped(self):
        out = markdown_to_html("### Apply\n- **Job** <script>alert(1)</script>")
        self.assertNotIn("<script>", out)
        self.assertIn("<strong>Job</strong>", out)

    def test_digest_escapes_job_titles(self):
        row = {"key": "k", "title": "<img src=x onerror=alert(1)>", "company": "A", "location": "Pune",
               "url": "https://x/1", "source": "naukri", "score": 80, "tier": "Strong", "dream": 0,
               "matched": "[]", "basic": "[]", "gaps": "[]"}
        html = build_digest([row], [], 0, PROFILE, None, {"emails": 1, "new_jobs": 1})
        self.assertNotIn("<img src=x", html)


if __name__ == "__main__":
    unittest.main()
