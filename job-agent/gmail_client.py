"""Minimal Gmail API wrapper: read job-alert emails and send the digest to yourself."""
import base64
import os
from datetime import datetime, timezone
from email.mime.text import MIMEText
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# readonly to read alerts, send to email the digest to your own address
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly",
          "https://www.googleapis.com/auth/gmail.send"]


class SignInRequired(Exception):
    """Google needs you to sign in again, and nobody is there to do it (a scheduled run)."""


class Gmail:
    def __init__(self, folder: Path, interactive: bool | None = None):
        # The scheduled launcher sets JOBAGENT_UNATTENDED=1. Then nobody can approve a sign-in page, so
        # fail at once (and say why) instead of waiting forever for a browser. (isatty() can't tell:
        # on Windows the null device counts as a terminal.)
        if interactive is None:
            interactive = os.environ.get("JOBAGENT_UNATTENDED") != "1"
        creds_file, token_file = folder / "credentials.json", folder / "token.json"
        creds = Credentials.from_authorized_user_file(token_file, SCOPES) if token_file.exists() else None
        if creds and not creds.valid and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:  # Google expires tokens of "Testing" apps after 7 days
                creds = None
        if not creds or not creds.valid:
            if not interactive:
                raise SignInRequired("Google sign-in expired. Run `agent.py dump` in PowerShell and approve it.")
            if not creds_file.exists():
                raise SystemExit(f"Missing {creds_file}. See README step 1 to create it.")
            # Opens your browser so you can approve access yourself.
            creds = InstalledAppFlow.from_client_secrets_file(creds_file, SCOPES).run_local_server(
                port=0, timeout_seconds=600)
        token_file.write_text(creds.to_json())
        self.api = build("gmail", "v1", credentials=creds, cache_discovery=False)

    def alerts(self, query: str, limit: int):
        """Yield (msg_id, sender, date_iso, html) for messages matching the Gmail search query."""
        resp = self.api.users().messages().list(userId="me", q=query, maxResults=limit).execute()
        for ref in resp.get("messages", []):
            msg = self.api.users().messages().get(userId="me", id=ref["id"], format="full").execute()
            headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}
            when = datetime.fromtimestamp(int(msg["internalDate"]) / 1000, tz=timezone.utc).date().isoformat()
            yield ref["id"], headers.get("from", ""), when, _html_body(msg["payload"])

    def send_to_self(self, subject: str, html: str):
        me = self.api.users().getProfile(userId="me").execute()["emailAddress"]
        msg = MIMEText(html, "html", "utf-8")
        msg["to"], msg["from"], msg["subject"] = me, me, subject
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        self.api.users().messages().send(userId="me", body={"raw": raw}).execute()
        return me


def _html_body(payload) -> str:
    """Find the text/html part (falling back to text/plain) in a possibly nested MIME payload."""
    found = {}

    def walk(part):
        mime, data = part.get("mimeType", ""), part.get("body", {}).get("data")
        if data and mime in ("text/html", "text/plain") and mime not in found:
            found[mime] = base64.urlsafe_b64decode(data).decode("utf-8", "replace")
        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload)
    return found.get("text/html") or found.get("text/plain", "")
