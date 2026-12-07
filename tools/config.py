"""Shared configuration, secrets, email, and YouTube auth helpers for ai-social-pipeline.

Nothing in this repository holds credentials, tokens, or personal addresses.

Secrets lookup order for get_section(name):
1. Optional external helper specified by SOCIAL_SECRETS_HELPER in the form
   "/path/to/folder|module_name:func_name" (lets you plug in AWS Secrets Manager,
   1Password, or an OS keyring without modifying repo code).
2. A JSON file outside the repository named by SOCIAL_SECRETS_FILE
   (default: ~/.ai-social-pipeline/secrets.json), shaped like:
       {
         "youtube_oauth": { "installed": { ... } },
         "smtp": { "host": "...", "port": 587, "user": "...", "password": "...", "from": "..." },
         "sms": { "mobile": "+1..." }
       }

All machine-specific paths and account handles can be overridden with
environment variables so the scripts stay portable across machines.
"""

# Standard library
import importlib
import json
import os
import shutil
import smtplib
import sys
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = Path(os.environ.get("SOCIAL_APP_DIR", Path.home() / ".ai-social-pipeline"))
STATE_DIR = Path(os.environ.get("SOCIAL_STATE_DIR", APP_DIR / "state"))
SECRETS_FILE = Path(os.environ.get("SOCIAL_SECRETS_FILE", APP_DIR / "secrets.json"))
SECRETS_HELPER = os.environ.get("SOCIAL_SECRETS_HELPER", "").strip()
MAIL_HELPER = os.environ.get("SOCIAL_MAIL_HELPER", "").strip()

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _load_hook(spec: str) -> Callable[..., Any]:
    """
    Load a callable from a "<dir>|<module>:<attr>" or "<module>:<attr>" string.

    Args:
        spec: Hook specification string

    Returns:
        The imported callable
    """
    folder = ""
    target = spec
    if "|" in spec:
        folder, target = spec.split("|", 1)
    if folder and folder not in sys.path:
        sys.path.insert(0, folder)
    mod_name, attr_name = target.split(":", 1)
    mod = importlib.import_module(mod_name)
    return getattr(mod, attr_name)


def get_section(name: str) -> Dict[str, Any]:
    """
    Return one named section of secrets ({key: value}).

    Args:
        name: Top-level section name in the secrets store (e.g. "youtube_oauth", "smtp").

    Returns:
        Dictionary of configuration values for that section.
    """
    if SECRETS_HELPER:
        return _load_hook(SECRETS_HELPER)(name)
    if not SECRETS_FILE.is_file():
        raise SystemExit(
            f"No secrets file found at {SECRETS_FILE}. Set SOCIAL_SECRETS_FILE to a JSON file "
            f"outside the repository containing section {name!r} (see README.md)."
        )
    data = json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
    if name not in data:
        raise SystemExit(f"Section {name!r} is missing from {SECRETS_FILE}.")
    return data[name]


def default_browser_exe() -> Path:
    """
    Locate Microsoft Edge (or a browser overridden via SOCIAL_BROWSER_EXE).

    Returns:
        Path to the browser executable (may not exist on non-Windows hosts unless configured).
    """
    override = os.environ.get("SOCIAL_BROWSER_EXE", "").strip()
    if override:
        return Path(override)
    which = shutil.which("msedge") or shutil.which("microsoft-edge")
    if which:
        return Path(which)
    for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        base = os.environ.get(env_key)
        if base:
            candidate = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if candidate.exists():
                return candidate
    return Path("msedge")


def forbidden_ports() -> set[int]:
    """
    Return debug ports reserved by other local pipelines, read from SOCIAL_FORBIDDEN_PORTS.

    Returns:
        Set of integer TCP ports that morning_posts.py will refuse to attach to.
    """
    raw = os.environ.get("SOCIAL_FORBIDDEN_PORTS", "")
    return {int(p.strip()) for p in raw.split(",") if p.strip().isdigit()}


def send_email(to: str, subject: str, body_html: str, tokens_file: Optional[str] = None) -> None:
    """
    Send an HTML notification email via SMTP or a custom SOCIAL_MAIL_HELPER hook.

    Args:
        to: Recipient email address
        subject: Message subject line
        body_html: HTML message body
        tokens_file: Optional token path passed through to a custom mail helper
    """
    if not to or to.startswith("<"):
        raise SystemExit("Set SOCIAL_NOTIFY_TO to your email address before sending notifications.")

    if MAIL_HELPER:
        _load_hook(MAIL_HELPER)(to=to, subject=subject, body_html=body_html, tokens_file=tokens_file)
        return

    cfg = get_section("smtp")
    msg = EmailMessage()
    msg["From"] = cfg.get("from", cfg["user"])
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content("This notification requires an HTML-capable mail viewer.")
    msg.add_alternative(body_html, subtype="html")

    host = cfg["host"]
    port = int(cfg.get("port", 587))
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        if cfg.get("starttls", True):
            smtp.starttls()
            smtp.ehlo()
        if cfg.get("user") and cfg.get("password"):
            smtp.login(cfg["user"], cfg["password"])
        smtp.send_message(msg)


def fetch_notification_messages(since: datetime, max_pages: int = 20) -> List[Dict[str, Any]]:
    """
    Fetch recent mailbox messages for X/LinkedIn reply-notification parsing.

    Returns an empty list unless SOCIAL_MAIL_READER is configured as a
    "<dir>|<module>:<func>" hook returning message dicts (id, internetMessageId,
    subject, from, receivedDateTime, bodyPreview, and optional body_html).
    Leaving it unset lets Bluesky reply monitoring run with zero mailbox setup.

    Args:
        since: Return messages received at or after this UTC timestamp
        max_pages: Maximum pages to read

    Returns:
        List of message dicts
    """
    reader = os.environ.get("SOCIAL_MAIL_READER", "").strip()
    if not reader:
        return []
    return _load_hook(reader)(since=since, max_pages=max_pages)


def fetch_message_body(message_id: str) -> str:
    """
    Fetch the full HTML body for one message ID when SOCIAL_MAIL_BODY_READER is set.

    Args:
        message_id: Mail provider message ID

    Returns:
        HTML body string (empty if unavailable)
    """
    reader = os.environ.get("SOCIAL_MAIL_BODY_READER", "").strip()
    if not reader:
        return ""
    return _load_hook(reader)(message_id)


def get_youtube_service(
    client_secret_file: Optional[str] = None,
    token_file: Optional[str] = None,
) -> Any:
    """
    Build an authenticated YouTube Data API v3 service using OAuth 2.0.

    Client config is loaded from client_secret_file, YOUTUBE_CLIENT_SECRET_FILE,
    or the "youtube_oauth" section of SOCIAL_SECRETS_FILE. The cached OAuth token
    lives outside the repository (SOCIAL_YOUTUBE_TOKEN, default
    ~/.ai-social-pipeline/youtube_token.json).

    Args:
        client_secret_file: Optional path to Google OAuth client JSON
        token_file: Optional path to cached OAuth token JSON

    Returns:
        Authenticated googleapiclient YouTube v3 Resource
    """
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token_path = Path(
        token_file or os.environ.get("SOCIAL_YOUTUBE_TOKEN", APP_DIR / "youtube_token.json")
    )
    token_path.parent.mkdir(parents=True, exist_ok=True)

    credentials = None
    if token_path.exists():
        try:
            credentials = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_SCOPES)
        except Exception:
            credentials = None

    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except Exception:
            credentials = None

    if not credentials or not credentials.valid:
        secret_path = client_secret_file or os.environ.get("YOUTUBE_CLIENT_SECRET_FILE", "").strip()
        if secret_path:
            flow = InstalledAppFlow.from_client_secrets_file(secret_path, YOUTUBE_SCOPES)
        else:
            flow = InstalledAppFlow.from_client_config(get_section("youtube_oauth"), YOUTUBE_SCOPES)
        credentials = flow.run_local_server(port=0)

    token_path.write_text(credentials.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=credentials)
