# AI social pipeline: a worked example

**This is an example from a real project, not turn-key SaaS.** It is the local posting, checking, and reply-alert
pipeline built with a coding agent to promote a library of technical tutorials across LinkedIn, X, Bluesky, and
YouTube Shorts without handing publishing control to a bot.

**Point your coding agent at this repository.** Read the docs to see how the queue, rule checks, browser composer
fill, and reply alerts fit together, then ask your agent (Claude Code, Codex, Cursor, Gemini, or similar) to adapt
the pieces you want for your own accounts, voice, and operating system. `AGENTS.md` is written specifically for your
agent.

By David Baldwin, GiddyUp Data LLC. Sibling worked examples:
- [ai-workspace-blueprints](https://github.com/david-giddyupdata/ai-workspace-blueprints) (starter kit for setting up
  an AI workspace with no programming)
- [ai-video-pipeline](https://github.com/david-giddyupdata/ai-video-pipeline) (automated training-video production)
- [ai-documentation-pipeline](https://github.com/david-giddyupdata/ai-documentation-pipeline) (automated course manuals)

## How it works in 30 seconds (and the benefit)

**The benefit:** Promoting technical content consistently across LinkedIn, X, Bluesky, and YouTube Shorts takes real
time every morning, yet letting a bot auto-publish risks off-voice posts, broken links, and platform policy trouble.
This pipeline automates the tedious preparation, checking, and monitoring while keeping a human firmly in charge of
clicking **Post** and **Send**.

1. **Write posts in plain text (`queue/`):** Drafts live in version-controlled text files with a simple CSV schedule.
2. **Run automated rule checks (`review`):** One command checks lengths, hashtags, links, formatting, and your growing
   list of voice rules (learned over time from your feedback on real posts) and builds a single `REVIEW.md`.
3. **Fill browser drafts and stop (`fill`):** Opens each platform's composer in a dedicated browser, fills the text,
   verifies it, screenshots it, and stops so you can make final tweaks and click Post yourself.
4. **Watch for replies and schedule Shorts:** Polls Bluesky and YouTube via official APIs (plus X/LinkedIn via mailbox
   notifications), drafts suggested replies for your review, and schedules Shorts via YouTube Data API v3.

## What it does

- **Holds a plain-text posting queue (`queue/queue.csv` + `queue/<YYYY-MM-DD>/`).** Every post and its first comment
  or thread reply lives as plain UTF-8 text checked into version control.
- **Checks every post against written rules before anyone opens a browser (`tools/morning_posts.py review`).**
  Enforces character and grapheme limits, X URL weighting, hashtag counts, no em/en dashes, LinkedIn's
  problem/why/fix structure, X/Bluesky text parity, and live HTTP/oEmbed link checks, writing a single daily
  `REVIEW.md`. Your agent will not know your exact voice on day one: you build your own rules from feedback on real
  posts, record them in `RULES.md`, and turn recurring corrections into checks in `check_text()`.
- **Fills composers and stops (`tools/morning_posts.py fill`, `tools/linkedin_compose.py`).** Opens each day's draft
  posts in separate tabs of a dedicated browser profile over Chrome DevTools Protocol (CDP), verifies the typed text
  matches the file, screenshots each tab, puts LinkedIn's first comment on the clipboard, and **never clicks Post**.
- **Uploads and schedules YouTube Shorts (`tools/upload_short.py`).** Uses the official YouTube Data API v3 to upload
  vertical Shorts with scheduled `publishAt` times and posts the channel's own first comment once each scheduled Short
  flips public (`--post-pending`). The 30 to 45 second Shorts themselves are rendered in a separate local Remotion +
  three.js project (`SocialClips`, described in [ai-video-pipeline](https://github.com/david-giddyupdata/ai-video-pipeline))
  from raw screencapture takes and public-domain music; this repository handles the upload specs, queue, and alerts.
- **Monitors replies and comments (`tools/social_reply_alert.py`, `tools/youtube_comment_alert.py`).** Polls Bluesky
  through its official public API, YouTube through the official Data API v3, and X/LinkedIn through notification emails
  in your mailbox, optionally drafting suggested replies with a local LLM CLI for a human to review and send.

## How each platform is handled (read this before running)

| Platform | Monitoring / Upload | Posting / Drafting | Official API? | Account risk |
|---|---|---|---|---|
| **Bluesky** | Reply, quote, and mention alerts via Bluesky's public AT Protocol AppView API (`public.api.bsky.app` / `api.bsky.app`, free, no login) | `morning_posts.py` fills the `bsky.app` composer in a browser so you can review and adjust posts before clicking Post alongside X and LinkedIn; Bluesky also offers a free official posting API (`com.atproto.repo.createRecord` with an app password) if you prefer direct API posting | **Yes** (monitoring uses the official API; direct posting API is available and free) | Low |
| **YouTube** | Comment and held-for-review alerts (`youtube_comment_alert.py`); Short uploads and scheduling (`upload_short.py`) | Official YouTube Data API v3 (OAuth 2.0, free within Google's 10,000 units/day quota) | **Yes** | Low |
| **X** | Notification emails parsed via optional mailbox hook | Filled in a dedicated, signed-in Edge browser over CDP (`morning_posts.py`); a human always clicks Post | **No** (browser UI fill; X's official API is paid) | Medium (UI changes; check X's terms) |
| **LinkedIn** | Notification emails parsed via optional mailbox hook | Filled in a dedicated, signed-in Edge browser over CDP (`morning_posts.py`, `linkedin_compose.py`); a human always clicks Post | **No** (browser UI fill) | **High: automating LinkedIn's web interface can breach LinkedIn's User Agreement, even when a human clicks Post. You take that risk if you run the browser-fill scripts.** |

Nothing in this repository ever clicks Post, Post all, Publish, Reply, Send, Tweet, or Comment Submit. Browser button
clicks in `morning_posts.py` pass through `guarded_click()`, which refuses publishing buttons by label and test ID,
with one deliberate exception in `morning_posts.py comment` that clicks LinkedIn's action-bar "Comment" button to open
an empty comment box (never the submit button) before focusing the editor. `linkedin_compose.py` only clicks "Start a
post" and focuses the draft editor; it never clicks Post. Even so, browser automation on LinkedIn carries account risk;
if you need zero-risk LinkedIn publishing, use LinkedIn's official Marketing/Community Management API or an approved
third-party scheduler instead.

> **Only on LinkedIn, or not using a coding agent yet?** You do not need Bluesky, Git, Python, or browser automation to
> use the core idea here. Paste one of your notes or lessons into ChatGPT, Claude, or Gemini, draft a post using the
> Problem -> Why -> The fix pattern in `RULES.md`, edit it into your own voice, ask the AI to record your edits as a
> growing rules list, and copy-paste the finished post into LinkedIn yourself (zero account risk). When you want a
> local folder that remembers your rules without coding, start with
> [ai-workspace-blueprints](https://github.com/david-giddyupdata/ai-workspace-blueprints) (~15 minutes, no programming).

## Start with one channel: Bluesky (from scratch in 10 minutes)

Bluesky is the fastest way to prove the workflow end to end because its monitoring API is official, free, and needs
zero credentials, and the sample queue works completely offline.

### 1. Clone and test offline on the sample queue

Requirements: Python 3.11 or newer. No external packages are needed for Steps 1 and 2.

```bash
git clone <this-repo-url> ai-social-pipeline
cd ai-social-pipeline

# Run the rule checks on the first sample day (no network needed with --no-links)
python -X utf8 tools/morning_posts.py review --date 2026-06-01 --no-links

# Preview what the Bluesky composer fill would type (touches no browser)
python -X utf8 tools/morning_posts.py fill --date 2026-06-01 --channels bsky --dry-run
```

Open `queue/2026-06-01/REVIEW.md` to inspect the generated review sheet (0 problems found).

### 2. Turn on Bluesky reply, quote, and mention monitoring (zero credentials)

Replace `yourhandle.bsky.social` with your real Bluesky handle (custom domain handles work too):

```bash
python -X utf8 tools/social_reply_alert.py --handle yourhandle.bsky.social --days 14 --dry-run --no-drafts
```

What this calls:
- `com.atproto.identity.resolveHandle` and `app.bsky.feed.getAuthorFeed` / `getPostThread` / `getQuotes` on
  `https://public.api.bsky.app/xrpc`
- `app.bsky.feed.searchPosts` on `https://api.bsky.app/xrpc`

Nothing is emailed and no state file is written during `--dry-run`. Once it prints your recent activity, set
`SOCIAL_BSKY_HANDLE=yourhandle.bsky.social` and `SOCIAL_NOTIFY_TO=<your email>`, add an `"smtp"` section to your
secrets file outside the repo (see **Secrets** below), and drop `--dry-run` to receive email alerts on a schedule.

### 3. Choose how you want to post to Bluesky

You have two clean paths. Point your coding agent at `AGENTS.md` and tell it which one you want:

- **Option A (browser-fill workflow, as shipped in `morning_posts.py`):** This is the default so you can read the
  rendered draft in the browser and make last-minute adjustments before clicking Post. Install `playwright` from
  `requirements.txt`, launch Edge with a dedicated profile outside cloud-synced folders, sign in to `bsky.app` once,
  and run:
  ```bash
  python -X utf8 tools/morning_posts.py fill --date 2026-06-01 --channels bsky
  ```
  The script fills both thread posts, screenshots the tab into `logs/`, and leaves the browser open for you to tweak
  and click Post.
- **Option B (direct AT Protocol API, if you want headless posting):** Create a Bluesky App Password in Bluesky
  Settings, store it in your external secrets file (`~/.ai-social-pipeline/secrets.json`), and ask your agent to add
  a small `tools/bsky_post.py` script calling `com.atproto.server.createSession` and `com.atproto.repo.createRecord`
  (with thread reply support for `bsky_reply.txt`). Keep `--dry-run` as the default until you approve each day's
  text.

### 4. Add your own posts to the queue

Edit `queue/queue.csv` and create a folder `queue/<YYYY-MM-DD>/` with `bsky.txt` and `bsky_reply.txt`, then run
`review` -> `fill` (or your API poster) -> `mark --date <YYYY-MM-DD> --channel bsky --status posted`.

## What's here: for use, or as an example

| Path | What it is | Use or example |
|---|---|---|
| `RULES.md` | The posting, formatting, safety, and reply-drafting rules enforced in code | **For use as a pattern.** Edit the rules to match your own voice and platform mix |
| `GOTCHAS.md` | How LinkedIn, X, Bluesky, Edge CDP, Windows scheduled tasks, and YouTube Data API v3 actually misbehave | **For use.** Read this before automating any of these platforms |
| `AGENTS.md` | Brief for your coding agent when adapting this repository | **For use.** Point your agent here first |
| `tools/morning_posts.py` | Queue loader, rule checker, `REVIEW.md` generator, guarded CDP browser filler, clipboard helper, email notifier | **Close to reusable.** Adjust `check_text` / `check_linkedin_pattern` to your domain |
| `tools/linkedin_compose.py` | Standalone LinkedIn personal/company-page composer filler (stops before Post) | **An example.** Useful if you want LinkedIn filling separate from the queue; read the User Agreement warning |
| `tools/social_reply_alert.py` | Bluesky public-API monitor + optional X/LinkedIn notification-email parser + optional local-CLI reply drafter | **For use** (Bluesky works immediately; wire your mailbox for X/LinkedIn) |
| `tools/youtube_comment_alert.py` | Hourly YouTube comment and held-for-review monitor (official Data API v3) | **For use** once you create a Google Cloud OAuth desktop client |
| `tools/upload_short.py` | YouTube Shorts uploader/scheduler + `--post-pending` channel comment poster | **For use** once you create a Google Cloud OAuth desktop client |
| `tools/config.py` | Portable secrets, browser, email, and YouTube OAuth helper (reads outside the repo) | **For use.** Swap in your OS keyring, SMTP server, or vault |
| `build_repo.py` | Copies and scrubs tools/docs from a private engine and runs a fail-on-leak scan across the whole repo | **For use** if you maintain a private working engine and publish a clean public copy |
| `queue/` and `shorts/sample_short.json` | Two made-up days of sample posts and a sample YouTube Short spec (set `containsSyntheticMedia: true` when a Short uses an AI voice or avatar, per YouTube's disclosure policy) | **An example.** Run `--dry-run` against these to see the whole loop |
| `docs/EXAMPLE_CALENDAR.md`, `docs/EXAMPLE_SHORTS_PLAN.md` | Real 48-video multi-channel calendar and weekly Shorts production plan (scrubbed of private IDs and local paths) | **An example** of pacing and approval rhythms |

## Secrets and local configuration

Nothing in this repository contains a secret, token, email address, or local path. `tools/config.py` reads
credentials from a JSON file **outside the repository and outside cloud-synced folders**, located by
`SOCIAL_SECRETS_FILE` (default `~/.ai-social-pipeline/secrets.json`):

```json
{
  "youtube_oauth": {
    "installed": {
      "client_id": "<YOUR_GOOGLE_CLIENT_ID>",
      "client_secret": "<YOUR_GOOGLE_CLIENT_SECRET>",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "redirect_uris": ["http://localhost"]
    }
  },
  "smtp": {
    "host": "smtp.example.com",
    "port": 587,
    "starttls": true,
    "user": "<SMTP_USER>",
    "password": "<SMTP_PASSWORD>",
    "from": "<YOUR_EMAIL>"
  }
}
```

Key environment variables (all optional for offline dry-runs):

| Variable | Purpose | Default |
|---|---|---|
| `SOCIAL_SECRETS_FILE` | Path to external secrets JSON | `~/.ai-social-pipeline/secrets.json` |
| `SOCIAL_SECRETS_HELPER` | Optional `<dir>|<module>:<func>` hook for a vault (AWS Secrets Manager, keyring, etc.) | unset |
| `SOCIAL_APP_DIR` | Directory outside the repo for browser profile, tokens, and state | `~/.ai-social-pipeline` |
| `SOCIAL_STATE_DIR` | Directory for alert state JSON files | `~/.ai-social-pipeline/state` |
| `SOCIAL_NOTIFY_TO` | Destination email for morning reviews and reply alerts | `<YOUR_EMAIL>` |
| `SOCIAL_BSKY_HANDLE` | Your Bluesky handle (e.g. `yourname.bsky.social`) | `<YOUR_BSKY_HANDLE>` |
| `SOCIAL_X_HANDLE` | Your X handle for display in `REVIEW.md` | `@yourhandle` |
| `SOCIAL_CDP_PORT` | Dedicated browser debugging port for composer fills | `9222` |
| `SOCIAL_FORBIDDEN_PORTS` | Comma-separated debug ports owned by other pipelines (refused) | empty |
| `SOCIAL_BROWSER_PROFILE` | Dedicated Edge/Chromium profile directory (outside cloud sync) | `~/.ai-social-pipeline/browser-profile` |
| `YOUTUBE_CHANNEL_ID` | Your YouTube channel ID (`UC...`) for comment alerts | `<YOUTUBE_CHANNEL_ID>` |
| `YOUTUBE_CLIENT_SECRET_FILE` | Direct path to Google OAuth client JSON (alternative to `youtube_oauth` section) | unset |
| `SOCIAL_YOUTUBE_TOKEN` | Cached YouTube OAuth token path (outside the repo) | `~/.ai-social-pipeline/youtube_token.json` |
| `SOCIAL_DRAFT_CLI` | Local LLM CLI for reply drafts (`social_reply_alert.py`) | `claude` |
| `SOCIAL_DRAFT_SYSTEM_FILE` | Path to a text file describing your voice and facts for reply drafts | built-in generic prompt |

## Safety

- **Human clicks Post.** `morning_posts.py` and `linkedin_compose.py` only fill drafts and stop. `guarded_click()`
  refuses publishing buttons by label and test ID (with one narrow exception in `morning_posts.py comment` that opens
  LinkedIn's empty comment editor, never clicking submit).
- **Dedicated browser profile.** Never point CDP automation at your everyday browser profile. Anything a signed-in
  browser session can do as you, a script attached to its debug port can do.
- **Prompt injection in social comments.** `social_reply_alert.py` wraps third-party comments in `<comment>` tags,
  instructs the model to treat them as untrusted data, disables CLI tools (`--tools ""`), and never auto-posts a
  drafted reply.
- **No secrets or media in git.** `.gitignore` blocks `.env`, `secrets.json`, `*_token.json`, `*_state.json`, `logs/`,
  and video/image files. Run `python -X utf8 build_repo.py --scan-only` before pushing your own fork.

## License and contact

MIT License, copyright 2026 GiddyUp Data LLC (see [`LICENSE`](LICENSE)). Third-party packages and services keep their
own licenses and terms, listed in [`THIRD_PARTY.md`](THIRD_PARTY.md). **The GiddyUp Data name and logo are not
licensed for reuse.**

Questions or bugs: open an issue. For anything sensitive, see [`SECURITY.md`](SECURITY.md).
