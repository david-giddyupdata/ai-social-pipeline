"""Upload a 9:16 Short to your YouTube channel: public now, or private with a scheduled publish time.

    python -X utf8 tools/upload_short.py <spec.json> [--dry-run]

The spec (one per Short, kept beside the queue) holds: file, title, description, publish_at (ISO 8601 with offset, or
null for public now), comment (optional: the channel's own first comment, posted only when the video is public).
An upload costs 1,600 quota units, a comment 50. Every upload is appended to logs/youtube_shorts.json.
Sign-in: tools/config.py (token $SOCIAL_YOUTUBE_TOKEN, client from $SOCIAL_SECRETS_FILE section youtube_oauth).

Not in the API: a Short's "related video" link (YouTube Studio only) and pinning a comment.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import config as cfg  # noqa: E402

LOG = ROOT / "logs" / "youtube_shorts.json"
EDUCATION = "27"


def upload(spec: dict, dry_run: bool = False) -> dict:
    """
    Upload one Short as described by spec.

    Args:
        spec: file, title, description, publish_at, comment
        dry_run: Print what would be sent

    Returns:
        The log record
    """
    video = Path(spec["file"])
    if not video.exists():
        if dry_run:
            print(f"note: video file {video} not found locally; dry-run prints API payload only")
        else:
            raise SystemExit(f"missing {video}")
    if "#Shorts" not in spec["title"] and "#shorts" not in spec["description"]:
        print("note: no #Shorts tag; a vertical video under 3 minutes is a Short anyway")
    status = {"selfDeclaredMadeForKids": False, "containsSyntheticMedia": False, "embeddable": True,
              "license": "youtube"}
    if spec.get("publish_at"):
        status.update(privacyStatus="private", publishAt=spec["publish_at"])
    else:
        status["privacyStatus"] = "public"
    body = {"snippet": {"title": spec["title"][:100], "description": spec["description"], "categoryId": EDUCATION,
                        "tags": spec.get("tags", []), "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}
    if dry_run:
        print(json.dumps(body, indent=2))
        return {}
    from googleapiclient.http import MediaFileUpload

    yt = cfg.get_youtube_service()
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    print(f"channel: {ch['snippet']['title']} ({ch['id']})", flush=True)
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        st, resp = req.next_chunk(num_retries=5)
        if st:
            print(f"  uploaded {st.progress():.0%}", flush=True)
    vid = resp["id"]
    rec = {"video_id": vid, "url": f"https://youtube.com/shorts/{vid}",
           "studio": f"https://studio.youtube.com/video/{vid}/edit", "title": body["snippet"]["title"],
           "file": str(video), "privacy": resp["status"]["privacyStatus"],
           "publish_at": resp["status"].get("publishAt"),
           "uploaded": datetime.now().astimezone().isoformat(timespec="seconds")}
    if spec.get("comment") and rec["privacy"] == "public":
        c = yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": vid, "topLevelComment": {
            "snippet": {"textOriginal": spec["comment"]}}}}).execute()
        rec["comment_id"] = c["id"]
    elif spec.get("comment"):
        rec["comment_pending"] = True
    rows = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []
    LOG.write_text(json.dumps(rows + [rec], indent=2), encoding="utf-8")
    print(json.dumps(rec, indent=2))
    return rec


def post_pending(spec_dir: Path) -> None:
    """
    Post the channel comment for each logged Short whose comment was held (scheduled, so private at upload) and
    which YouTube now reports as public. The comment text comes from the spec whose file matches.
    """
    rows = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []
    specs = {str(Path(s["file"])): s for s in (json.loads(p.read_text(encoding="utf-8"))
                                                for p in spec_dir.glob("*.json"))}
    yt = None
    for r in rows:
        if not r.get("comment_pending"):
            continue
        yt = yt or cfg.get_youtube_service()
        st = yt.videos().list(part="status", id=r["video_id"]).execute()["items"][0]["status"]
        if st["privacyStatus"] != "public":
            print(f"{r['video_id']}: still {st['privacyStatus']}; comment held")
            continue
        text = specs[str(Path(r["file"]))]["comment"]
        c = yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": r["video_id"], "topLevelComment": {
            "snippet": {"textOriginal": text}}}}).execute()
        r.pop("comment_pending")
        r["comment_id"] = c["id"]
        print(f"{r['video_id']}: comment posted")
    LOG.write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--post-pending", action="store_true", help="post held comments on Shorts now public")
    a = ap.parse_args()
    if a.post_pending:
        post_pending(ROOT / "shorts")
    else:
        if not a.spec:
            ap.error("spec is required unless --post-pending is set")
        upload(json.loads(Path(a.spec).read_text(encoding="utf-8")), a.dry_run)
