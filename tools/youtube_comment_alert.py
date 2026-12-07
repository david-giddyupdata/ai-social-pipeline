"""
Email the reviewer when someone comments on a YouTube video.

YouTube's own comment emails are batched and unreliable, so this checks the channel through the Data API and sends
one email listing every new comment and reply since the last check, including comments YouTube held for review
(those stay invisible until the reviewer approves them in Studio). Nothing is sent when there is nothing new.

Run hourly by the Windows scheduled task "YouTube comment alert" (see tools/README or the
handoff). Cost: about 2 quota units a run (commentThreads.list is 1 unit a page), so ~50 a day of the 10,000.

Usage:
    python -X utf8 tools/youtube_comment_alert.py            # check and email if new
    python -X utf8 tools/youtube_comment_alert.py --dry-run  # print instead of emailing
    python -X utf8 tools/youtube_comment_alert.py --days 14 --dry-run  # look further back

State (seen comment IDs, last run) lives outside cloud-synced folders: ~/.ai-social-pipeline/youtube_comment_alert_state.json. The first
run reports the last --days days (default 7).
"""

# Standard library
import argparse
import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

# Local
ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import config as cfg  # noqa: E402

CHANNEL_ID = os.environ.get("YOUTUBE_CHANNEL_ID", "<YOUTUBE_CHANNEL_ID>")
NOTIFY_TO = os.environ.get("SOCIAL_NOTIFY_TO", "<YOUR_EMAIL>")
STATE = cfg.STATE_DIR / "youtube_comment_alert_state.json"
LOG = ROOT / "logs" / "youtube_comment_alert.log"
MAX_PAGES = 5  # per moderation status; 100 threads a page


def load_state() -> Dict[str, Any]:
    """Return the saved state, or an empty one on the first run."""
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"seen": [], "last_run": None}


def fetch_comments(youtube: Any, since: datetime) -> List[Dict[str, Any]]:
    """
    List comments and replies on the channel's videos posted after `since`, newest first.

    Args:
        youtube: An authenticated YouTube service
        since: Only comments published after this time are returned

    Returns:
        One dict per comment: id, video_id, author, text, published, held (True if held for review), is_reply
    """
    found: List[Dict[str, Any]] = []
    for status in ("published", "heldForReview", "likelySpam"):
        token = None
        for _ in range(MAX_PAGES):
            params = dict(part="snippet,replies", allThreadsRelatedToChannelId=CHANNEL_ID, maxResults=100,
                          order="time", moderationStatus=status, textFormat="plainText")
            if token:
                params["pageToken"] = token
            resp = youtube.commentThreads().list(**params).execute()
            older = False
            for thread in resp.get("items", []):
                top = thread["snippet"]["topLevelComment"]
                entries = [(top, False)] + [(r, True) for r in thread.get("replies", {}).get("comments", [])]
                for c, is_reply in entries:
                    s = c["snippet"]
                    published = datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
                    if published <= since:
                        if not is_reply:
                            older = True
                        continue
                    if s.get("authorChannelId", {}).get("value") == CHANNEL_ID:
                        continue  # the reviewer's own replies
                    found.append({
                        "id": c["id"], "video_id": thread["snippet"].get("videoId", ""),
                        "author": s.get("authorDisplayName", ""), "text": s.get("textDisplay", ""),
                        "published": published, "held": status != "published", "is_reply": is_reply,
                    })
            token = resp.get("nextPageToken")
            # Threads are ordered by latest activity, so a new reply can sit on an old thread; stop only when a
            # whole page is older than `since`.
            if not token or (older and all(
                    datetime.fromisoformat(t["snippet"]["topLevelComment"]["snippet"]["publishedAt"]
                                           .replace("Z", "+00:00")) <= since and
                    datetime.fromisoformat(t["snippet"].get("updatedAt", t["snippet"]["topLevelComment"]
                                           ["snippet"]["updatedAt"]).replace("Z", "+00:00")) <= since
                    for t in resp.get("items", []))):
                break
    found.sort(key=lambda c: c["published"], reverse=True)
    return found


def video_titles(youtube: Any, ids: List[str]) -> Dict[str, str]:
    """Return {video_id: title} for the given IDs (1 quota unit per 50)."""
    titles: Dict[str, str] = {}
    ids = [i for i in dict.fromkeys(ids) if i]
    for i in range(0, len(ids), 50):
        resp = youtube.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()
        titles.update({v["id"]: v["snippet"]["title"] for v in resp.get("items", [])})
    return titles


def build_email(comments: List[Dict[str, Any]], titles: Dict[str, str]) -> str:
    """Return the HTML body listing each comment with links to answer it."""
    rows = []
    for c in comments:
        title = html.escape(titles.get(c["video_id"], c["video_id"]))
        link = f"https://www.youtube.com/watch?v={c['video_id']}&lc={c['id']}"
        kind = "Reply" if c["is_reply"] else "Comment"
        held = (' <b style="color:#b00">HELD FOR REVIEW: approve it in Studio or nobody sees it</b>'
                if c["held"] else "")
        when = c["published"].astimezone().strftime("%a %b %d, %I:%M %p")
        rows.append(f"<p><b>{html.escape(c['author'])}</b> on <a href=\"{link}\">{title}</a> ({kind}, {when}){held}"
                    f"<br>{html.escape(c['text']).replace(chr(10), '<br>')}</p>")
    studio = f"https://studio.youtube.com/channel/{CHANNEL_ID}/comments/inbox"
    return ("<p>New YouTube comments on your brand videos. Reply within a few hours if you can; early replies help "
            f"the video.</p>{''.join(rows)}<p><a href=\"{studio}\">Open the Studio comments inbox</a></p>")


def main() -> None:
    """Check for new comments and email the reviewer a list, or print it with --dry-run."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="Print instead of emailing; state is not updated")
    ap.add_argument("--days", type=int, default=7, help="How far back the first run looks (default 7)")
    args = ap.parse_args()

    state = load_state()
    now = datetime.now(timezone.utc)
    since = (datetime.fromisoformat(state["last_run"]) - timedelta(hours=2) if state["last_run"] and not args.dry_run
             else now - timedelta(days=args.days))
    if args.dry_run and (CHANNEL_ID.startswith("<") or (
            not cfg.SECRETS_FILE.is_file() and not os.environ.get("YOUTUBE_CLIENT_SECRET_FILE")
            and not cfg.SECRETS_HELPER)):
        print(f"DRY RUN: YOUTUBE_CHANNEL_ID={CHANNEL_ID}  since={since:%Y-%m-%d %H:%M} UTC")
        print("Set YOUTUBE_CHANNEL_ID and configure SOCIAL_SECRETS_FILE (section 'youtube_oauth') "
              "or YOUTUBE_CLIENT_SECRET_FILE to query YouTube live.")
        return
    youtube = cfg.get_youtube_service()
    seen = set(state["seen"])
    new = [c for c in fetch_comments(youtube, since) if c["id"] not in seen]
    titles = video_titles(youtube, [c["video_id"] for c in new]) if new else {}

    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{now:%Y-%m-%d %H:%M} UTC  new={len(new)} held={sum(c['held'] for c in new)}"
    if args.dry_run:
        print(line)
        for c in new:
            print(f"- {c['published']:%m-%d %H:%M} {'HELD ' if c['held'] else ''}{c['author']} on "
                  f"{titles.get(c['video_id'], c['video_id'])}: {c['text'][:120]!r}")
        return
    if new:
        held = sum(c["held"] for c in new)
        subject = (f"YouTube: {len(new)} new comment{'s' if len(new) != 1 else ''}"
                   + (f" ({held} held for review)" if held else ""))
        cfg.send_email(NOTIFY_TO, subject, build_email(new, titles))
    state["seen"] = (list(seen) + [c["id"] for c in new])[-5000:]
    state["last_run"] = now.isoformat()
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state), encoding="utf-8")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # the scheduled task runs windowless (pythonw), so failures must land in the log
        import traceback
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M} FAILED\n{traceback.format_exc()}\n")
        raise
