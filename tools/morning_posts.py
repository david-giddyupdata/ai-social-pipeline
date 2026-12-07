"""
The morning posting routine: lay out the day's LinkedIn, X and Bluesky posts for the reviewer to review, fill each composer
in its own tab of the automation Edge, and stop. The reviewer reads each one and clicks Post himself.

NOTHING IN THIS FILE CLICKS POST, POST ALL, REPLY OR A COMMENT'S SUBMIT BUTTON. Every click goes through
guarded_click(), which refuses those buttons, and no click happens after text is typed except X's and Bluesky's
"add another post" button, which is checked first.

    python -X utf8 tools/morning_posts.py review  [--date D]
    python -X utf8 tools/morning_posts.py fill    [--date D] [--channels linkedin,x,bsky] [--dry-run]
                                                                [--force-desktop] [--no-desktop-gate]
    python -X utf8 tools/morning_posts.py clip    [--date D]                 # first comment -> clipboard
    python -X utf8 tools/morning_posts.py comment --date D [--dry-run]       # (fallback) type it in
    python -X utf8 tools/morning_posts.py mark    --date D --channel C --status posted [--url U]
    python -X utf8 tools/morning_posts.py notify  [--date D] [--dry-run]     # email the reviewer the path
    python -X utf8 tools/morning_posts.py morning [--date D] [--dry-run]     # review, fill, notify
                                                                                            # (the scheduled task)

The queue is queue/queue.csv (one row per channel per post); a day's texts are in
queue/<YYYY-MM-DD>/. Only rows with status draft or approved are filled.

The browser is the Edge on debug port <BROWSER_DEBUG_PORT> (profile ~/.ai-social-pipeline/<file>), started here
if it isn't running. Ports <BROWSER_DEBUG_PORT>, <BROWSER_DEBUG_PORT> and <BROWSER_DEBUG_PORT> belong to another pipeline's browsers and are refused.

Per-machine settings (optional, outside cloud-synced folders, no secrets): ~/.ai-social-pipeline/<file>, e.g. on
a secondary machine running the scheduled job:
    {"machine": "secondary", "desktop_gate": false,
     "mail_tokens_file": "~/.ai-social-pipeline/<file>", "log_name": "morning_posts_secondary.log"}
"desktop_gate": false skips the desktop recording check (it's about the desktop's screen, not this machine's), the
same as passing --no-desktop-gate. "machine" names where the drafts wait, in REVIEW.md and the email. Without the
file, everything behaves as on the desktop.
"""

# Standard library
import argparse
import csv
import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date as Date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
QUEUE_DIR = ROOT / "queue"
QUEUE_CSV = QUEUE_DIR / "queue.csv"
LOGS = ROOT / "logs"
TOOLS = ROOT / "tools"

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import config as cfg  # noqa: E402

CDP_PORT = int(os.environ.get("SOCIAL_CDP_PORT", "9222"))
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
FORBIDDEN_PORTS = cfg.forbidden_ports()
EDGE = cfg.default_browser_exe()
PROFILE = Path(os.environ.get("SOCIAL_BROWSER_PROFILE", cfg.APP_DIR / "browser-profile"))
_desktop_env = os.environ.get("SOCIAL_DESKTOP_STATUS_SCRIPT", "").strip()
DESKTOP_STATUS: Optional[Path] = Path(_desktop_env) if _desktop_env else None
NOTIFY_TO = os.environ.get("SOCIAL_NOTIFY_TO", "<YOUR_EMAIL>")
MACHINE_CONFIG = Path(os.environ.get("SOCIAL_MACHINE_CONFIG", cfg.APP_DIR / "machine.json"))


def load_machine_config(path: Path = MACHINE_CONFIG) -> Dict[str, Any]:
    """
    Read this machine's settings (see the module docstring). A missing or unreadable file means desktop defaults.

    Args:
        path: The JSON file

    Returns:
        The settings dict (possibly empty)
    """
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


MACHINE = load_machine_config()
DESKTOP_GATE = bool(MACHINE.get("desktop_gate", True))   # --no-desktop-gate turns it off for one run
MACHINE_NAME = str(MACHINE.get("machine", "")).strip()    # "" on the desktop

CHANNELS = ("linkedin", "x", "bsky")
STATUSES = ("draft", "approved", "posted", "skipped")
FILLABLE = ("draft", "approved")
FIELDS = ["date", "channel", "kind", "slug", "video_id", "text_file", "reply_file", "status", "posted_url", "notes"]
X_HANDLE = os.environ.get("SOCIAL_X_HANDLE", "@yourhandle")
BSKY_HANDLE = os.environ.get("SOCIAL_BSKY_HANDLE", "@yourhandle.bsky.social")
CHANNEL_NAME = {"linkedin": "LinkedIn", "x": f"X ({X_HANDLE})", "bsky": f"Bluesky ({BSKY_HANDLE})"}
REPLY_NAME = {"linkedin": "first comment", "x": "second post of the thread", "bsky": "second post of the thread"}

X_LIMIT = 280
X_URL_WEIGHT = 23
BSKY_LIMIT = 300
HASHTAGS = {"linkedin": (2, 3), "x": (0, 1), "bsky": (0, 1)}   # X posts Bluesky's exact text (the reviewer, 2026-12-07)
URL_RE = re.compile(r"https?://[^\s]+")
TAG_RE = re.compile(r"(?<![\w&])#\w+")
DASH_RE = re.compile("\u2014|\u2013| -- ")          # em dash, en dash, or a double hyphen used as one
# Add your own domain-specific rule regexes here over time as you review drafts and catch
# recurring mistakes (see RULES.md: rules are built iteratively from per-post feedback).

# Buttons that publish. guarded_click() refuses any element whose label or test id matches one of these.
FORBIDDEN_LABEL = re.compile(r"^\s*(post|post all|publish|publish post|reply|send|tweet|repost|comment|submit)\s*$",
                             re.I)
FORBIDDEN_TESTID = {"tweetButton", "tweetButtonInline", "composerPublishBtn"}

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ai-social-pipeline-morning-posts/1.0"

log = logging.getLogger("morning_posts")


# --------------------------------------------------------------------------------------------------------------------
# Queue
# --------------------------------------------------------------------------------------------------------------------

def load_queue(path: Path = QUEUE_CSV) -> List[Dict[str, str]]:
    """
    Read the queue.

    Args:
        path: The queue CSV

    Returns:
        One dict per row, keyed by FIELDS
    """
    with path.open(newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def save_queue(rows: List[Dict[str, str]], path: Path = QUEUE_CSV) -> None:
    """
    Write the queue back, atomically (temp file, then replace).

    Args:
        rows: The queue rows
        path: The queue CSV
    """
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    tmp.replace(path)


def day_rows(rows: List[Dict[str, str]], day: str, channels: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """
    The queue rows for one day, in channel order.

    Args:
        rows: The whole queue
        day: YYYY-MM-DD
        channels: Limit to these channels (default all)

    Returns:
        The day's rows
    """
    chans = channels or list(CHANNELS)
    picked = [r for r in rows if r["date"] == day and r["channel"] in chans]
    return sorted(picked, key=lambda r: CHANNELS.index(r["channel"]))


def read_text(rel: str) -> str:
    """Read a queue text file (path relative to queue/), without its trailing newline."""
    if not rel:
        return ""
    p = QUEUE_DIR / rel
    return p.read_text(encoding="utf-8").rstrip("\n") if p.exists() else ""


def mark(day: str, channel: str, status: str, url: Optional[str] = None, path: Path = QUEUE_CSV) -> Dict[str, str]:
    """
    Set a row's status (and posted URL).

    Args:
        day: YYYY-MM-DD
        channel: linkedin, x or bsky
        status: draft, approved, posted or skipped
        url: The live post's URL, if known
        path: The queue CSV

    Returns:
        The updated row
    """
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    rows = load_queue(path)
    hits = [r for r in rows if r["date"] == day and r["channel"] == channel]
    if not hits:
        raise SystemExit(f"No queue row for {day} {channel}.")
    for r in hits:
        r["status"] = status
        if url:
            r["posted_url"] = url
    save_queue(rows, path)
    return hits[0]


# --------------------------------------------------------------------------------------------------------------------
# Lengths and text checks
# --------------------------------------------------------------------------------------------------------------------

def _x_char_weight(ch: str) -> int:
    """X's weighted length: Latin and common punctuation count 1, everything else (CJK, emoji) counts 2."""
    cp = ord(ch)
    if cp <= 0x10FF or 0x2000 <= cp <= 0x200D or 0x2010 <= cp <= 0x201F or 0x2032 <= cp <= 0x2037:
        return 1
    return 2


def x_length(text: str) -> int:
    """
    Length as X counts it: every URL is 23, other characters by X's weights.

    Args:
        text: The post

    Returns:
        The weighted length
    """
    n = 0
    pos = 0
    for m in URL_RE.finditer(text):
        n += sum(_x_char_weight(c) for c in unicodedata.normalize("NFC", text[pos:m.start()]))
        n += X_URL_WEIGHT
        pos = m.end()
    n += sum(_x_char_weight(c) for c in unicodedata.normalize("NFC", text[pos:]))
    return n


def grapheme_length(text: str) -> int:
    """
    Approximate grapheme count (Bluesky's limit unit): code points, less combining marks, variation selectors,
    zero-width joiners and the character each joiner attaches. Exact for plain text; close for emoji sequences.
    (The `regex` module's \\X would be exact; it isn't installed.)

    Args:
        text: The post

    Returns:
        The grapheme count
    """
    n = 0
    skip_next = False
    for ch in unicodedata.normalize("NFC", text):
        if skip_next:
            skip_next = False
            continue
        if ch == "\u200d":
            skip_next = True
            continue
        if unicodedata.combining(ch) or 0xFE00 <= ord(ch) <= 0xFE0F or 0x1F3FB <= ord(ch) <= 0x1F3FF:
            continue
        n += 1
    return n


def check_text(channel: str, text: str, reply: str) -> List[str]:
    """
    Rule checks for one channel's post and its reply/comment.

    Args:
        channel: linkedin, x or bsky
        text: The main post
        reply: The first comment (LinkedIn) or second thread post (X, Bluesky)

    Returns:
        Problems found (empty when all is well)
    """
    problems = []
    if not text:
        problems.append("main text is empty")
    for label, t in (("post", text), ("reply", reply)):
        if DASH_RE.search(t):
            problems.append(f"{label} has an em/en dash or ' -- '")
    if channel == "linkedin":
        if URL_RE.search(text):
            problems.append("LinkedIn body has a link (links go in the first comment)")
    elif URL_RE.search(text):
        problems.append("main post has a link (links go in the second post)")
    # Hook for your own domain/voice checks added from per-post feedback (see RULES.md).
    lo, hi = HASHTAGS[channel]
    tags = len(TAG_RE.findall(text))
    if not lo <= tags <= hi:
        problems.append(f"{tags} hashtags (want {lo}-{hi})")
    if channel == "x":
        for label, t in (("post", text), ("reply", reply)):
            if x_length(t) > X_LIMIT:
                problems.append(f"X {label} is {x_length(t)} > {X_LIMIT}")
    if channel == "bsky":
        for label, t in (("post", text), ("reply", reply)):
            if grapheme_length(t) > BSKY_LIMIT:
                problems.append(f"Bluesky {label} is {grapheme_length(t)} > {BSKY_LIMIT}")
    return problems


def check_linkedin_pattern(text: str) -> List[str]:
    """
    LinkedIn text tutorials follow the reviewer's 12-07 pattern: the problem in one line, then "Why:", then "The fix:", then
    the first-comment line. Native-video (Short) posts are exempt.

    Args:
        text: The LinkedIn post

    Returns:
        Problems found (empty when all is well)
    """
    problems = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines or "?" in lines[0]:
        problems.append("opening line should state the problem, not ask a question")
    for label in ("Why:", "The fix:"):
        if not any(ln.startswith(label) for ln in lines):
            problems.append(f"no paragraph starting '{label}'")
    if not any("first comment" in ln for ln in lines):
        problems.append("no line pointing to the first comment")
    return problems


def check_x_matches_bsky(rows: List[Dict[str, str]]) -> List[str]:
    """
    X and Bluesky post the same words, ending "Video in the reply." (the reviewer, 2026-12-07).

    Args:
        rows: The day's queue rows

    Returns:
        Problems found (empty when all is well, or when the day has no X/Bluesky pair)
    """
    by = {r["channel"]: r for r in rows if r["channel"] in ("x", "bsky") and r["status"] != "skipped"}
    if len(by) < 2:
        return []
    problems = []
    for label, key in (("post", "text_file"), ("second post", "reply_file")):
        if read_text(by["x"][key]) != read_text(by["bsky"][key]):
            problems.append(f"X and Bluesky {label}s differ (they post the same text)")
    if not read_text(by["bsky"]["text_file"]).endswith("Video in the reply."):
        problems.append("post should end 'Video in the reply.'")
    return problems


def length_note(channel: str, t: str) -> str:
    """A one-line length summary for REVIEW.md."""
    if channel == "x":
        return f"{x_length(t)}/{X_LIMIT} (X weighting, URLs = 23)"
    if channel == "bsky":
        return f"{grapheme_length(t)}/{BSKY_LIMIT} graphemes"
    return f"{len(t)} characters"


# --------------------------------------------------------------------------------------------------------------------
# Link checks
# --------------------------------------------------------------------------------------------------------------------

def _http(url: str, method: str, timeout: int = 15) -> Tuple[int, str]:
    """One HTTP request; returns (status, body or reason). Status 0 means no response."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(200_000).decode("utf-8", "replace") if method == "GET" else ""
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, str(e.reason)
    except Exception as e:  # DNS, timeout, TLS
        return 0, str(e)


def check_link(url: str) -> Tuple[bool, str]:
    """
    Check one link. YouTube links go through oEmbed (which returns the video or playlist title); other links get
    HEAD, falling back to GET when the server refuses HEAD.

    Args:
        url: The link

    Returns:
        (ok, detail)
    """
    host = urllib.parse.urlparse(url).netloc.lower()
    if host.endswith(("youtube.com", "youtu.be")):
        q = urllib.parse.urlencode({"url": url, "format": "json"})
        status, body = _http(f"https://www.youtube.com/oembed?{q}", "GET")
        if status == 200:
            try:
                return True, f"oEmbed 200: {json.loads(body).get('title', '')}"
            except json.JSONDecodeError:
                return True, "oEmbed 200"
        return False, f"oEmbed {status}: {body[:120]}"
    status, detail = _http(url, "HEAD")
    if status in (403, 405, 501) or status == 0:
        status, detail = _http(url, "GET")
    return 200 <= status < 400, f"HTTP {status}" + ("" if 200 <= status < 400 else f": {detail[:120]}")


def links_in(texts: List[str]) -> List[str]:
    """Unique URLs in the texts, in order (trailing punctuation stripped)."""
    seen: List[str] = []
    for t in texts:
        for m in URL_RE.findall(t):
            u = m.rstrip(".,;:)!?")
            if u not in seen:
                seen.append(u)
    return seen


# --------------------------------------------------------------------------------------------------------------------
# Desktop status
# --------------------------------------------------------------------------------------------------------------------

def desktop_state() -> Tuple[str, str]:
    """
    Ask an external desktop_status.py who has the desktop.

    Returns:
        (state, line): state is FREE, HELD, WARNING, HANDS_OFF, UNKNOWN or OFF (the gate is off on this machine);
        line is the tool's own output
    """
    if not DESKTOP_GATE:
        where = MACHINE_NAME or "this machine"
        return "OFF", f"desktop recording check off on {where} (it guards the desktop's screen, not this one)"
    if DESKTOP_STATUS is None:
        return "FREE", "no external desktop lock script configured"
    if not DESKTOP_STATUS.exists():
        return "UNKNOWN", f"{DESKTOP_STATUS} not found"
    try:
        out = subprocess.run([sys.executable, "-X", "utf8", str(DESKTOP_STATUS), "show"], capture_output=True,
                             text=True, timeout=30, cwd=str(DESKTOP_STATUS.parents[1]),
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        return "UNKNOWN", f"desktop_status failed: {e}"
    line = (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else ""
    for key, state in (("HANDS OFF", "HANDS_OFF"), ("WARNING", "WARNING"), ("HELD", "HELD"), ("FREE", "FREE")):
        if line.upper().startswith(key):
            return state, line
    return "UNKNOWN", line or f"exit {out.returncode}, no output"


def desktop_blocks_fill(state: str, force: bool) -> Optional[str]:
    """
    Decide whether the desktop state stops a fill.

    A take (WARNING, HANDS OFF) records the screen and drives the real mouse: never fill then. the reviewer's hold (HELD)
    can mean he's recording or reviewing on the recording monitor: skip unless he runs fill himself with --force-desktop.

    Args:
        state: From desktop_state()
        force: --force-desktop

    Returns:
        The reason to skip, or None to go ahead
    """
    if state in ("WARNING", "HANDS_OFF"):
        return f"desktop is {state.replace('_', ' ')} (a recording take is running or about to start)"
    if state == "HELD" and not force:
        return "desktop is HELD by the reviewer (pass --force-desktop when you run fill yourself)"
    return None


# --------------------------------------------------------------------------------------------------------------------
# REVIEW.md
# --------------------------------------------------------------------------------------------------------------------

def build_review(day: str, rows: List[Dict[str, str]], check_links: bool = True,
                 desktop: Optional[Tuple[str, str]] = None) -> str:
    """
    Build the day's REVIEW.md text.

    Args:
        day: YYYY-MM-DD
        rows: The day's queue rows
        check_links: Run the HTTP/oEmbed checks
        desktop: (state, line) from desktop_state(), or None to ask now

    Returns:
        The Markdown
    """
    desktop = desktop or desktop_state()
    weekday = Date.fromisoformat(day).strftime("%A")
    out = [f"# Morning posts: {weekday} {day}", ""]
    if not rows:
        out += ["Nothing queued for this day.", ""]
        return "\n".join(out)
    if MACHINE_NAME:
        out += [f"Built on the {MACHINE_NAME}: the composers are filled in the automation Edge there, and the "
                "commands below run there.", ""]
    out += [f"Desktop: {desktop[1]}", ""]
    block = desktop_blocks_fill(desktop[0], force=False)
    if block:
        out += [f"**The scheduled fill is skipped:** {block}. Run fill yourself when you're ready (command below).", ""]
    texts: List[str] = []
    all_problems = 0
    for r in rows:
        ch = r["channel"]
        text, reply = read_text(r["text_file"]), read_text(r["reply_file"])
        texts += [text, reply]
        problems = check_text(ch, text, reply)
        if ch == "linkedin" and r["kind"] == "tutorial":
            problems += check_linkedin_pattern(text)
        if r["status"] == "skipped":
            problems = []                       # a skipped row never posts, so its old text isn't held to new rules
        all_problems += len(problems)
        out += [f"## {CHANNEL_NAME[ch]}: status {r['status']}", "",
                f"{r['notes']} (video {r['video_id']})", "",
                f"Post, {length_note(ch, text)}. File: `{QUEUE_DIR / r['text_file']}`", "",
                "```text", text, "```", "",
                f"{REPLY_NAME[ch].capitalize()}, {length_note(ch, reply)}. File: `{QUEUE_DIR / r['reply_file']}`", "",
                "```text", reply, "```", ""]
        m = media_for(r) if ch == "linkedin" else {}
        if m:
            out += ["Media (the fill attaches it after the text): "
                    + "; ".join(f"{k} `{v}`" for k, v in m.items()), ""]
        if ch == "linkedin":
            out += ["The morning run puts this first comment on the clipboard of the secondary machine and the desktop (Ditto "
                    "keeps it): post, then paste it as the first comment. `clip --date D` copies it again.", ""]
        out += [("Checks: " + "; ".join(problems)) if problems else "Checks: all pass", ""]
        if r["posted_url"]:
            out += [f"Posted: {r['posted_url']}", ""]
    same = check_x_matches_bsky(rows)
    if same:
        all_problems += len(same)
        out += ["## X and Bluesky", "", "Checks: " + "; ".join(same), ""]
    out += ["## Links", ""]
    if check_links:
        for u in links_in(texts):
            ok, detail = check_link(u)
            all_problems += 0 if ok else 1
            out.append(f"- {'OK' if ok else 'FAIL'} {u} ({detail})")
    else:
        out += [f"- not checked: {u}" for u in links_in(texts)]
    tool = f'python -X utf8 "{TOOLS / "morning_posts.py"}"'
    out += ["", "## Commands", "", "```bash",
            f"{tool} fill --date {day}            # fill every composer in its own tab; you click Post",
            f"{tool} clip --date {day}            # put the LinkedIn first comment on this computer's clipboard",
            f"{tool} mark --date {day} --channel linkedin --status posted --url <post URL>",
            f"{tool} mark --date {day} --channel x --status posted",
            f"{tool} mark --date {day} --channel bsky --status skipped", "```", "",
            f"Problems found: {all_problems}", ""]
    return "\n".join(out)


def review(day: str, check_links: bool = True) -> Path:
    """
    Write queue/<day>/REVIEW.md.

    Args:
        day: YYYY-MM-DD
        check_links: Run the link checks

    Returns:
        The file's path
    """
    rows = day_rows(load_queue(), day)
    path = QUEUE_DIR / day / "REVIEW.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_review(day, rows, check_links), encoding="utf-8")
    return path


def append_review(day: str, heading: str, lines: List[str]) -> None:
    """Append a section (fill or comment results) to the day's REVIEW.md."""
    path = QUEUE_DIR / day / "REVIEW.md"
    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(["", f"## {heading} ({datetime.now():%H:%M})", ""] + lines + [""]))


# --------------------------------------------------------------------------------------------------------------------
# Browser
# --------------------------------------------------------------------------------------------------------------------

def cdp_alive(port: int = CDP_PORT) -> bool:
    """True when a browser answers on the debug port."""
    status, _ = _http(f"http://127.0.0.1:{port}/json/version", "GET", timeout=3)
    return status == 200


def ensure_edge(port: int = CDP_PORT, wait_s: int = 30) -> None:
    """
    Make sure the automation Edge is listening on its debug port, starting it if not.

    Args:
        port: The debug port (<BROWSER_DEBUG_PORT>)
        wait_s: How long to wait for a fresh Edge to answer
    """
    if port in FORBIDDEN_PORTS:
        raise SystemExit(f"Port {port} belongs to another pipeline's browser; refusing.")
    if cdp_alive(port):
        return
    if not EDGE.exists():
        raise SystemExit(f"Edge not found at {EDGE}")
    log.info("Starting Edge on port %s", port)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    # The occlusion and backgrounding flags keep pages rendering when the session is locked or the laptop lid is
    # shut (04:30 on the secondary machine); without them Edge can treat its window as hidden and stall the editors.
    subprocess.Popen([str(EDGE), f"--remote-debugging-port={port}", f"--user-data-dir={PROFILE}", "--no-first-run",
                      "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows",
                      "--disable-renderer-backgrounding", "--disable-background-timer-throttling"],
                     creationflags=flags, close_fds=True)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if cdp_alive(port):
            return
        time.sleep(1)
    raise SystemExit(f"Edge didn't answer on port {port} within {wait_s} s")


def guarded_click(loc: Any, why: str, force: bool = False) -> None:
    """
    Click an element unless it is a publishing button (Post, Post all, Reply, Comment, Send...). Raises instead.

    Args:
        loc: A Playwright locator
        why: What the click is for (logged)
        force: Playwright's force click (X's add button sits under an overlay)
    """
    label = (loc.get_attribute("aria-label") or "").strip()
    testid = (loc.get_attribute("data-testid") or "").strip()
    try:
        inner = loc.inner_text(timeout=2000).strip()
    except Exception:
        inner = ""
    if testid in FORBIDDEN_TESTID or FORBIDDEN_LABEL.match(label) or FORBIDDEN_LABEL.match(inner):
        raise RuntimeError(f"Refused to click a publishing button ({why}): label={label!r} text={inner!r} "
                           f"testid={testid!r}")
    log.info("click (%s): label=%r text=%r testid=%r", why, label, inner[:40], testid)
    loc.click(force=force, timeout=10000)


def type_lines(page: Any, text: str, newline: str = "Enter") -> None:
    """
    Type text into the focused editor, line by line. A line ending in a #hashtag or @mention gets a trailing space
    first, so the suggestion list closes and the line break can't pick a suggestion. Plain Enter is the newline: on
    X it never submits (only Ctrl/Cmd+Enter does, never pressed here), and Shift+Enter scrambled X's line order when a
    line ended in a URL (live test 2026-12-01). Proven with Enter on X, Bluesky and LinkedIn the same day.

    Args:
        page: The Playwright page
        text: The text
        newline: The key for a line break
    """
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line:
            page.keyboard.insert_text(line)
        last_word = line.split(" ")[-1] if line else ""
        if last_word.startswith(("#", "@")):
            page.keyboard.insert_text(" ")
        if i < len(lines) - 1:
            page.keyboard.press(newline)
        time.sleep(0.05)


def normalise(s: str) -> str:
    """Collapse whitespace so typed and expected text compare fairly."""
    return re.sub(r"\s+", " ", s).strip()


def fill_linkedin(page: Any, text: str, reply: str, media: Optional[Dict[str, Path]] = None) -> Dict[str, Any]:
    """
    LinkedIn: open the composer from the feed, type the post, attach any video (the comment comes later).

    Args:
        page: A fresh tab in the automation Edge
        text: The post
        reply: Unused here (the first comment is filled after posting)
        media: From media_for(): a video and optional thumbnail to attach after the text

    Returns:
        {"got": [editor text], "expected": [text]}, plus "media" when a video was attached
    """
    sys.path.insert(0, str(TOOLS))
    import linkedin_compose as lc  # proven live 2026-12-01
    from playwright.sync_api import TimeoutError as PwTimeout

    page.goto(lc.FEED)
    try:
        lc.composer_button(page).wait_for(timeout=25000)
    except PwTimeout:
        raise RuntimeError("LinkedIn composer button not found: is the profile signed in?")
    # 2026-12-02: the 04:30 run clicked "Start a post" before the feed's scripts were ready, so nothing opened and
    # the editor wait timed out. Let the page settle, then re-click until the editor shows (three tries).
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except PwTimeout:
        pass
    page.wait_for_timeout(3000)
    editor = page.locator("[contenteditable='true'][role='textbox']").first
    for attempt in range(3):
        try:
            lc.open_composer(page)
        except PwTimeout:
            guarded_click(lc.composer_button(page), "open LinkedIn composer")
        try:
            editor.wait_for(timeout=10000)
            break
        except PwTimeout:
            log.warning("LinkedIn composer did not open (try %d of 3)", attempt + 1)
            if "/sharing/compose" not in page.url:
                page.wait_for_timeout(3000)
    got = lc.fill(page, text)      # Enter between lines, trailing space after a #hashtag line: proven live
    out: Dict[str, Any] = {"got": [got], "expected": [text]}
    if media and media.get("video"):
        out["media"] = attach_linkedin_video(page, media["video"], media.get("thumbnail"))
    return out


def attach_linkedin_video(page: Any, video: Path, thumbnail: Optional[Path] = None) -> str:
    """
    Attach a video (and a custom cover image) to the open LinkedIn composer, then return to the text. No Post click.

    Proven live 2026-12-03: the composer's "Media" button opens a file chooser; the video lands in an "Editor"
    dialog with Thumbnail and Captions buttons and Back/Next; Thumbnail -> "Add video thumbnail" (image chooser) ->
    "Add"; Next returns to the composer with the typed text intact and the video under it.

    Args:
        page: The page with the composer open and the text already typed
        video: The MP4
        thumbnail: A JPG/PNG cover; without one LinkedIn uses the first frame

    Returns:
        What was attached, for the review
    """
    btn = page.get_by_role("button", name=re.compile(r"^(add )?media$|add a (photo|video)", re.I)).first
    with page.expect_file_chooser(timeout=15000) as fc:
        guarded_click(btn, "LinkedIn add media")
    fc.value.set_files(str(video))
    editor = page.get_by_role("dialog").filter(has_text="Editor").first
    nxt = editor.get_by_role("button", name=re.compile(r"^\s*Next\s*$"))
    nxt.wait_for(timeout=120000)   # the upload starts here; the dialog shows once the file is read
    done = f"video {video.name}"
    if thumbnail and thumbnail.exists():
        guarded_click(editor.get_by_role("button", name="Thumbnail"), "LinkedIn video thumbnail panel")
        with page.expect_file_chooser(timeout=15000) as fc2:
            guarded_click(editor.get_by_role("button", name="Add video thumbnail"), "choose thumbnail")
        fc2.value.set_files(str(thumbnail))
        add = editor.get_by_role("button", name=re.compile(r"^\s*Add\s*$"))
        page.wait_for_timeout(2000)
        guarded_click(add, "confirm thumbnail")
        page.wait_for_timeout(2000)
        done += f" + thumbnail {thumbnail.name}"
    guarded_click(nxt, "LinkedIn media editor Next (back to the composer)")
    page.wait_for_timeout(3000)
    if page.get_by_role("dialog").locator("video").count() < 1:
        raise RuntimeError("LinkedIn video did not show in the composer after Next")
    try:  # so the review screenshot shows the video, not only the text
        page.get_by_role("dialog").locator("video").first.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    return done


def media_for(row: Dict[str, str]) -> Dict[str, Path]:
    """
    A row's media, by name, beside its text file: <channel>_video.mp4 and <channel>_thumbnail.jpg/.png.

    Media files are never committed (the nightly checkpoint skips them); cloud sync carries them to the laptop.

    Args:
        row: A queue row

    Returns:
        {"video": Path, "thumbnail": Path} for whichever exist
    """
    if not row.get("text_file"):
        return {}
    folder = (QUEUE_DIR / row["text_file"]).parent
    ch = row["channel"]
    found: Dict[str, Path] = {}
    if (folder / f"{ch}_video.mp4").exists():
        found["video"] = folder / f"{ch}_video.mp4"
    for ext in ("jpg", "png"):
        if (folder / f"{ch}_thumbnail.{ext}").exists():
            found["thumbnail"] = folder / f"{ch}_thumbnail.{ext}"
            break
    return found


def fill_x(page: Any, text: str, reply: str) -> Dict[str, Any]:
    """
    X: compose page, first post, then the add button and the thread's second post.

    Args:
        page: A fresh tab
        text: The first post
        reply: The second post

    Returns:
        {"got": [...], "expected": [...]}
    """
    page.goto("https://x.com/compose/post")
    ed0 = page.locator("[data-testid='tweetTextarea_0']").first
    ed0.wait_for(timeout=25000)
    ed0.focus()                    # click() is intercepted by an overlay
    type_lines(page, text)
    time.sleep(0.5)
    guarded_click(page.locator("[data-testid='addButton']").first, "X add post to thread", force=True)
    ed1 = page.locator("[data-testid='tweetTextarea_1']").first
    ed1.wait_for(timeout=15000)
    ed1.focus()
    type_lines(page, reply)
    time.sleep(0.5)
    return {"got": [ed0.inner_text(), ed1.inner_text()], "expected": [text, reply]}


def bsky_add_button(page: Any) -> Any:
    """
    Find Bluesky's "add another post" (+) button, most robust locator first:
    1. an accessible name like "Add another post" / "Add new post" / "Add post";
    2. an aria-label containing both "add" and "post";
    3. last resort, by layout: the button nearest to the right of the composer's language button ("English").

    Args:
        page: The page with the composer open

    Returns:
        A locator
    """
    by_name = page.get_by_role("button", name=re.compile(r"add (another |new )?post|add to thread", re.I))
    if by_name.count():
        return by_name.first
    by_label = page.locator("[aria-label*='add' i][aria-label*='post' i]")
    if by_label.count():
        return by_label.first
    lang = page.get_by_role("button", name=re.compile(r"English|language", re.I)).first
    box = lang.bounding_box()
    if not box:
        raise RuntimeError("Bluesky: can't find the language button to locate the + button")
    best, best_dx = None, 1e9
    buttons = page.get_by_role("button")
    for i in range(buttons.count()):
        b = buttons.nth(i)
        bb = b.bounding_box()
        if not bb:
            continue
        overlap = bb["y"] < box["y"] + box["height"] and bb["y"] + bb["height"] > box["y"]
        dx = bb["x"] - (box["x"] + box["width"])
        if overlap and 0 <= dx < best_dx:
            best, best_dx = b, dx
    if best is None:
        raise RuntimeError("Bluesky: no button to the right of the language button")
    return best


def fill_bsky(page: Any, text: str, reply: str) -> Dict[str, Any]:
    """
    Bluesky: open the composer from the home feed ("What's up?"), type the first post, add a second post.

    Args:
        page: A fresh tab
        text: The first post
        reply: The second post

    Returns:
        {"got": [...], "expected": [...]}
    """
    page.goto("https://bsky.app/")
    opener = page.get_by_text(re.compile(r"^What.s up\?$")).first     # straight or curly apostrophe
    opener.wait_for(timeout=25000)
    guarded_click(opener, "open Bluesky composer")
    editors = page.locator("[contenteditable='true']")
    editors.first.wait_for(timeout=15000)
    editors.first.focus()
    type_lines(page, text)
    time.sleep(0.5)
    before = editors.count()
    guarded_click(bsky_add_button(page), "Bluesky add post to thread")
    deadline = time.time() + 10
    while editors.count() <= before and time.time() < deadline:
        time.sleep(0.25)
    if editors.count() <= before:
        raise RuntimeError("Bluesky: the second editor didn't appear after the + click")
    editors.last.focus()
    type_lines(page, reply)
    time.sleep(0.5)
    return {"got": [editors.first.inner_text(), editors.last.inner_text()], "expected": [text, reply]}


FILLERS = {"linkedin": fill_linkedin, "x": fill_x, "bsky": fill_bsky}


def plan_fill(day: str, channels: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """
    What fill would type where, for the day's fillable rows.

    Args:
        day: YYYY-MM-DD
        channels: Limit to these channels

    Returns:
        One dict per channel: channel, url, steps (list of (target, text))
    """
    plan = []
    for r in day_rows(load_queue(), day, channels):
        if r["status"] not in FILLABLE:
            continue
        ch, text, reply = r["channel"], read_text(r["text_file"]), read_text(r["reply_file"])
        if ch == "linkedin":
            steps = [("feed -> composer button -> [contenteditable][role=textbox] (Enter between lines)", text)]
            m = media_for(r)
            if m.get("video"):
                steps.append(("Media button -> file chooser -> Editor dialog (Thumbnail, Next); no Post click",
                              "  ".join(f"{k}: {v}" for k, v in m.items())))
            url = "https://www.linkedin.com/feed/"
        elif ch == "x":
            steps = [("[data-testid=tweetTextarea_0] (focus, Enter between lines)", text),
                     ("[data-testid=addButton] click(force) -> [data-testid=tweetTextarea_1]", reply)]
            url = "https://x.com/compose/post"
        else:
            steps = [("'What's up?' -> first [contenteditable] (Enter between lines)", text),
                     ("+ button (add post) -> last [contenteditable]", reply)]
            url = "https://bsky.app/"
        plan.append({"channel": ch, "url": url, "steps": steps})
    return plan


def fill(day: str, channels: Optional[List[str]] = None, dry_run: bool = False,
         force_desktop: bool = False) -> List[Dict[str, Any]]:
    """
    Fill each channel's composer in its own tab, read each editor back, screenshot it, and stop.

    Args:
        day: YYYY-MM-DD
        channels: Limit to these channels
        dry_run: Print what would be typed where; touch no browser
        force_desktop: Fill even while the reviewer holds the desktop (never during a take)

    Returns:
        One result dict per channel
    """
    plan = plan_fill(day, channels)
    if not plan:
        print(f"Nothing to fill for {day} (no draft/approved rows).")
        return []
    state, line = desktop_state()
    block = desktop_blocks_fill(state, force_desktop)
    if dry_run:
        print(f"DRY RUN for {day}. Desktop: {line}" + (f" -> a real run would SKIP: {block}" if block else ""))
        print(f"Would attach to {CDP_URL} (starting Edge with profile {PROFILE} if it isn't running).")
        for p in plan:
            print(f"\n=== {p['channel']}: new tab -> {p['url']}")
            for target, text in p["steps"]:
                print(f"--- type into {target}:")
                print(text)
        print("\nThen: read each editor back, screenshot each tab to logs/, and stop. No Post click.")
        return [{"channel": p["channel"], "dry_run": True} for p in plan]
    if block:
        msg = f"Fill skipped: {block}."
        print(msg)
        log.warning(msg)
        append_review(day, "Fill", [msg])
        return [{"channel": p["channel"], "skipped": block} for p in plan]

    from playwright.sync_api import sync_playwright

    ensure_edge()
    LOGS.mkdir(parents=True, exist_ok=True)
    rows = {r["channel"]: r for r in day_rows(load_queue(), day, channels) if r["status"] in FILLABLE}
    results = []
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)
        ctx = browser.contexts[0]
        for item in plan:
            ch = item["channel"]
            r = rows[ch]
            res: Dict[str, Any] = {"channel": ch}
            page = ctx.new_page()
            try:
                page.bring_to_front()
                m = media_for(r) if ch == "linkedin" else {}
                if m:
                    out = FILLERS[ch](page, read_text(r["text_file"]), read_text(r["reply_file"]), media=m)
                else:
                    out = FILLERS[ch](page, read_text(r["text_file"]), read_text(r["reply_file"]))
                res["match"] = [normalise(g) == normalise(e) for g, e in zip(out["got"], out["expected"])]
                res["got"] = out["got"]
                if "media" in out:
                    res["media"] = out["media"]
            except Exception as e:
                res["error"] = f"{type(e).__name__}: {e}"
                log.exception("fill %s failed", ch)
            shot = LOGS / f"morning_{day}_{ch}_{datetime.now():%H%M%S}.png"
            try:
                page.screenshot(path=str(shot))
                res["screenshot"] = str(shot)
            except Exception as e:
                res["screenshot_error"] = str(e)
            results.append(res)
        # No browser.close(): it would close the tabs the reviewer is about to review. The Edge keeps running.
    lines = []
    for res in results:
        if "error" in res:
            status = f"ERROR {res['error']}"
        else:
            status = "matches the file" if all(res["match"]) else f"MISMATCH {res['match']}: check before posting"
            if res.get("media"):
                status += f"; attached {res['media']} (wait for the upload to finish before Post)"
        lines.append(f"- {CHANNEL_NAME[res['channel']]}: {status}. Screenshot: `{res.get('screenshot', '-')}`")
    lines.append("")
    lines.append("Each composer is open in its own tab of the automation Edge. Read it, then click Post yourself.")
    append_review(day, "Fill", lines)
    (LOGS / f"morning_fill_{day}_{datetime.now():%H%M%S}.json").write_text(json.dumps(results, indent=1),
                                                                         encoding="utf-8")
    for line_ in lines:
        print(line_)
    return results


# --------------------------------------------------------------------------------------------------------------------
# LinkedIn first comment
# --------------------------------------------------------------------------------------------------------------------

ACTIVITY = "https://www.linkedin.com/in/me/recent-activity/all/"


def comment(day: str, dry_run: bool = False) -> Dict[str, Any]:
    """
    After the reviewer posts on LinkedIn: open the post (its URL from the queue if marked, else his recent activity),
    find the post whose text holds the post's first line, open its comment box and type the comment. Never
    submits. Any step that doesn't find exactly what it expects stops and leaves the comment as copy-paste text.

    Args:
        day: YYYY-MM-DD
        dry_run: Print the plan only

    Returns:
        A result dict
    """
    r = next((r for r in day_rows(load_queue(), day, ["linkedin"]) if r["status"] != "skipped"), None)
    if not r:
        raise SystemExit(f"No LinkedIn row for {day}.")
    text, reply = read_text(r["text_file"]), read_text(r["reply_file"])
    first_line = text.split("\n")[0].strip()
    target = r["posted_url"] or ACTIVITY
    if dry_run:
        print(f"DRY RUN: open {target}\nFind the post containing: {first_line!r}\n"
              f"Click its Comment button (before typing anything), type into its comment box "
              f"(Enter between lines):\n{reply}\nThen stop. The reviewer clicks the submit button.")
        return {"dry_run": True}
    state, line = desktop_state()
    if state in ("WARNING", "HANDS_OFF"):
        raise SystemExit(f"Desktop is {line}; not now.")

    from playwright.sync_api import sync_playwright

    ensure_edge()
    res: Dict[str, Any] = {"target": target}
    with sync_playwright() as p:
        ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
        snippet = first_line[:60]
        # The 2026-12 feed layout has hashed class names; a post is a listitem whose componentkey starts
        # "update-card", and its comment box is a textbox named "Text editor for creating comment". The older
        # selectors stay for the old layout.
        cards = ("[role='listitem'][componentkey^='update-card'], div.feed-shared-update-v2, "
                 "[data-urn^='urn:li:activity'], article")
        box_of = lambda card: card.locator("[role='textbox'][aria-label*='comment' i], [contenteditable='true']")
        # Right after posting, LinkedIn shows the new post at the top of the feed tab with its comment box already
        # open (2026-12-04: the activity page's Comment button opened no box). Use that box when it's there.
        page, post = None, None
        for pg in ctx.pages:
            if "linkedin.com/feed" not in pg.url:
                continue
            c = pg.locator(cards).filter(has_text=snippet).first
            if c.count() and box_of(c).count():
                page, post = pg, c
                break
        if page is None:
            page = ctx.new_page()
        page.bring_to_front()
        try:
            if post is None:
                page.goto(target)
                post = page.locator(cards).filter(has_text=snippet).first
                post.wait_for(timeout=25000)
            box = box_of(post)
            if not box.count():
                btn = post.get_by_role("button", name=re.compile(r"^Comment\b", re.I)).first
                btn.wait_for(timeout=10000)
                # The action-bar "Comment" opens the box. This is the only click on a "Comment"-labelled button,
                # made while the box is empty (LinkedIn disables submit on an empty box).
                log.info("click (open comment box)")
                btn.click(timeout=10000)
                box = box_of(post)
                box.first.wait_for(timeout=10000)
            editor = box.first
            if normalise(editor.inner_text()):
                raise RuntimeError("the comment box already has text; not typing twice")
            # Already commented? The card's text then holds the comment's first line (2026-12-04: a re-run typed a
            # second copy under a post the reviewer had already commented on).
            if post.inner_text().count(reply.split("\n")[0].strip()) > 0:
                raise RuntimeError("the post already has this comment; not typing it again")
            editor.click()
            # Shift+Enter for line breaks in a comment: plain Enter may submit a LinkedIn comment.
            type_lines(page, reply, newline="Shift+Enter")
            got = editor.inner_text()
            res["match"] = normalise(got) == normalise(reply)
            res["got"] = got
        except Exception as e:
            res["error"] = f"{type(e).__name__}: {e}"
        shot = LOGS / f"morning_{day}_linkedin_comment_{datetime.now():%H%M%S}.png"
        try:
            page.screenshot(path=str(shot))
            res["screenshot"] = str(shot)
        except Exception:
            pass
    if "error" in res:
        msg = f"Comment not filled ({res['error']}). Paste the first-comment block from this file instead."
    else:
        msg = ("Comment filled and matches the file; click Comment yourself." if res["match"]
               else "Comment filled but DOESN'T match the file: fix it before submitting.")
    append_review(day, "LinkedIn first comment", [msg, f"Screenshot: `{res.get('screenshot', '-')}`"])
    print(msg)
    return res


# --------------------------------------------------------------------------------------------------------------------
# Notify
# --------------------------------------------------------------------------------------------------------------------

def notify(day: str, review_path: Path, fill_results: List[Dict[str, Any]], dry_run: bool = False) -> str:
    """
    Email the reviewer the REVIEW.md path and the fill outcome (Graph, from his own mailbox).

    Args:
        day: YYYY-MM-DD
        review_path: The REVIEW.md
        fill_results: What fill returned
        dry_run: Print the email instead of sending

    Returns:
        The HTML body
    """
    weekday = Date.fromisoformat(day).strftime("%a")
    items = []
    for res in fill_results:
        name = CHANNEL_NAME.get(res["channel"], res["channel"])
        if res.get("skipped"):
            items.append(f"<li>{name}: not filled ({res['skipped']})</li>")
        elif res.get("error"):
            items.append(f"<li>{name}: fill failed ({res['error']})</li>")
        elif "match" in res:
            items.append(f"<li>{name}: {'filled, matches' if all(res['match']) else 'filled, MISMATCH'}</li>")
    filled = [r for r in fill_results if "match" in r and not r.get("error")]
    unfilled = [r for r in fill_results if r.get("skipped") or r.get("error")]
    on = f" on the {MACHINE_NAME}" if MACHINE_NAME else ""
    if filled and not unfilled:
        where = f"The drafts are waiting{on}: each composer is open in its own tab of the automation Edge."
    elif filled:
        where = (f"Some drafts are waiting{on} in the automation Edge; the others weren't filled "
                 "(see the list).")
    else:
        where = (f"The composers weren't filled. When you're ready, run <code>morning_posts.py fill</code>{on} "
                 "(the command is at the bottom of the review file).")
    body = (f"<p>Today's posts are ready to review:</p><p><b>{review_path}</b></p>"
            + (f"<ul>{''.join(items)}</ul>" if items else "")
            + f"<p>{where} Nothing is posted until you click Post. After the LinkedIn post, run "
              "<code>morning_posts.py comment</code> for the first comment.</p>")
    subject = f"Morning posts {weekday} {day}: " + ("ready to review" if filled and not unfilled
                                                     else "review (fill needs you)")
    if MACHINE_NAME:
        subject += f" on the {MACHINE_NAME}"
    if dry_run:
        print(f"DRY RUN email to {NOTIFY_TO}\nSubject: {subject}\n{body}")
        return body
    tokens = MACHINE.get("mail_tokens_file")
    cfg.send_email(to=NOTIFY_TO, subject=subject, body_html=body, tokens_file=tokens)
    log.info("notified %s", NOTIFY_TO)
    return body


# --------------------------------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------------------------------

def setup_logging() -> None:
    """Log to logs/morning_posts.log (and the console when there is one)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    handlers: List[logging.Handler] = [logging.FileHandler(LOGS / str(MACHINE.get("log_name", "morning_posts.log")), encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", handlers=handlers)


def set_clipboard(text: str) -> None:
    """Put text on the Windows clipboard (CF_UNICODETEXT, CRLF line breaks) with no window. Ditto keeps it."""
    import ctypes
    from ctypes import wintypes
    u32, k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GlobalAlloc.argtypes, k32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
    k32.GlobalLock.argtypes, k32.GlobalLock.restype = [wintypes.HGLOBAL], wintypes.LPVOID
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.argtypes, u32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    for _ in range(10):  # another app (Ditto) may hold the clipboard for a moment
        if u32.OpenClipboard(None):
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("couldn't open the clipboard")
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        ctypes.memmove(k32.GlobalLock(h), data, len(data))
        k32.GlobalUnlock(h)
        if not u32.SetClipboardData(13, h):  # CF_UNICODETEXT
            raise RuntimeError(f"SetClipboardData failed ({ctypes.get_last_error()})")
    finally:
        u32.CloseClipboard()


def clip(day: str) -> bool:
    """
    Put the day's LinkedIn first comment on this computer's clipboard (the reviewer posts, then pastes it from Ditto).
    Runs in the morning scheduled task or a standalone clipboard task.

    Args:
        day: YYYY-MM-DD

    Returns:
        True when a comment was copied, False on a day with no LinkedIn post
    """
    r = next((r for r in day_rows(load_queue(), day, ["linkedin"]) if r["status"] != "skipped"), None)
    if not r or not r["reply_file"]:
        log.info("clip: no LinkedIn post on %s", day)
        return False
    set_clipboard(read_text(r["reply_file"]))
    log.info("clip: LinkedIn first comment for %s on the clipboard", day)
    return True


def main() -> None:
    """Parse the command line and run a subcommand."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    today = Date.today().isoformat()

    s = sub.add_parser("review", help="write queue/<date>/REVIEW.md")
    s.add_argument("--date", default=today)
    s.add_argument("--no-links", action="store_true", help="skip the HTTP link checks")

    s = sub.add_parser("fill", help="fill each composer in its own tab; never posts")
    s.add_argument("--date", default=today)
    s.add_argument("--channels", default=",".join(CHANNELS))
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--force-desktop", action="store_true", help="fill even while the reviewer holds the desktop")
    s.add_argument("--no-desktop-gate", action="store_true", help="skip the desktop recording check (another machine)")

    s = sub.add_parser("comment", help="LinkedIn: fill the first comment on the posted post; never submits")
    s.add_argument("--date", default=today)
    s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("clip", help="put the day's LinkedIn first comment on this computer's clipboard")
    s.add_argument("--date", default=today)

    s = sub.add_parser("mark", help="set a queue row's status")
    s.add_argument("--date", required=True)
    s.add_argument("--channel", required=True, choices=CHANNELS)
    s.add_argument("--status", required=True, choices=STATUSES)
    s.add_argument("--url")

    s = sub.add_parser("notify", help="email the reviewer the REVIEW.md path")
    s.add_argument("--date", default=today)
    s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("morning", help="review, fill, notify (the scheduled task)")
    s.add_argument("--date", default=today)
    s.add_argument("--dry-run", action="store_true", help="dry-run fill and notify")
    s.add_argument("--no-desktop-gate", action="store_true", help="skip the desktop recording check (another machine)")

    a = ap.parse_args()
    setup_logging()
    if getattr(a, "no_desktop_gate", False):
        global DESKTOP_GATE
        DESKTOP_GATE = False
    try:
        if a.cmd == "review":
            print(review(a.date, check_links=not a.no_links))
        elif a.cmd == "fill":
            chans = [c.strip() for c in a.channels.split(",") if c.strip()]
            bad = [c for c in chans if c not in CHANNELS]
            if bad:
                raise SystemExit(f"Unknown channel(s): {bad}")
            fill(a.date, chans, a.dry_run, a.force_desktop)
        elif a.cmd == "comment":
            comment(a.date, a.dry_run)
        elif a.cmd == "clip":
            print("copied" if clip(a.date) else "no LinkedIn post that day")
        elif a.cmd == "mark":
            r = mark(a.date, a.channel, a.status, a.url)
            print(f"{r['date']} {r['channel']}: {r['status']}" + (f" {r['posted_url']}" if r["posted_url"] else ""))
        elif a.cmd == "notify":
            notify(a.date, QUEUE_DIR / a.date / "REVIEW.md", [], a.dry_run)
        elif a.cmd == "morning":
            if not day_rows(load_queue(), a.date):
                log.info("nothing queued for %s; no review, fill or email", a.date)
                return
            path = review(a.date)
            log.info("review: %s", path)
            try:
                results = fill(a.date, dry_run=a.dry_run)
            except BaseException as e:  # SystemExit from ensure_edge too: the reviewer still gets the review path
                log.exception("fill failed")
                results = [{"channel": "fill", "error": f"{type(e).__name__}: {e}"}]
                append_review(a.date, "Fill", [f"Fill failed: {type(e).__name__}: {e}. Run fill yourself."])
            try:
                clip(a.date)
            except Exception:
                log.exception("clip failed")
            notify(a.date, path, results, a.dry_run)
    except SystemExit:
        raise
    except Exception:
        log.exception("%s failed", a.cmd)
        raise


if __name__ == "__main__":
    main()
