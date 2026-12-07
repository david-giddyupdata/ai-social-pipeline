# Gotchas: how the platforms and tools actually misbehave

Every entry here came from a real failure while running this pipeline. Read the section for any platform you plan to
automate before writing new selectors or scheduling tasks.

## LinkedIn (browser composer and feed)

- **"Start a post" is not always an ARIA button.** On LinkedIn's 2026 feed, `get_by_role("button", name="Start a post")`
  can miss it. Match `button, [role=button], a` filtered by exact text (`Start a post`, `Create a post`, `Create`),
  and treat its appearance as the signed-in signal (URL checks alone missed completed logins).
- **The 2026 composer is a ProseMirror editor at `/sharing/compose`, not inside a `role=dialog`.** Target
  `[contenteditable='true'][role='textbox']` directly.
- **Clicking too early after `feed/` loads silently does nothing.** In early-morning unattended runs, clicking
  "Start a post" before LinkedIn's scripts finish hydrating leaves you on the feed until the editor wait times out.
  Wait for `networkidle`, pause a couple of seconds, and retry opening the composer up to 3 times.
- **Company admin pages open a submenu.** Clicking `"Create"` on a company page opens a menu; click the
  `"Start a post"` menuitem if it appears.
- **Trailing `#hashtag` or `@mention` at the end of a line hijacks `Enter`.** LinkedIn leaves an autocomplete popup
  open; pressing `Enter` picks the first suggestion instead of inserting a newline, and `Escape` can close the whole
  composer. Insert a trailing space before pressing `Enter` whenever a line ends with `#...` or `@...`.
- **Use `Shift+Enter` inside LinkedIn comments, `Enter` inside posts.** Plain `Enter` in a comment box can submit
  the comment early.
- **Feed cards use hashed class names.** Match `[role='listitem'][componentkey^='update-card']` alongside legacy
  `div.feed-shared-update-v2` and `article` selectors. Even then, putting the first comment on the clipboard and
  pasting after clicking Post is far more reliable than automating the comment box.
- **Comment re-run double-typing.** Before typing into a LinkedIn comment box, check both that the editor is empty
  and that the post card does not already contain the comment's first line.
- **Video uploads and thumbnails.** Attaching a video opens an `"Editor"` dialog with `"Thumbnail"` and `"Next"`
  buttons. LinkedIn's default cover is the first frame (often nearly blank for animated intros), so attach a custom
  JPG/PNG thumbnail there before clicking `"Next"`. Even after returning to the composer, wait for the background
  upload bar to complete before clicking Post.
- **Notification email routing.** LinkedIn sends comment and mention emails only to the account's **primary** email
  address. Forwarding from another mailbox is fragile; if you monitor LinkedIn via email notifications, make the
  monitored address primary on your LinkedIn account.
- **User Agreement risk.** LinkedIn's User Agreement prohibits automated access to its web UI. Even though nothing
  here clicks Post or scrapes profiles, running browser automation on LinkedIn can still trigger account restrictions.

## X (browser composer and limits)

- **`click()` on the composer is intercepted by an overlay.** Call `.focus()` on `[data-testid='tweetTextarea_0']`
  and `[data-testid='tweetTextarea_1']`, and pass `force=True` when clicking `[data-testid='addButton']`.
- **`Shift+Enter` scrambles line order when a line ends in a URL.** Use plain `Enter` for newlines in X's composer
  (only `Ctrl+Enter` / `Cmd+Enter` submits, and this repo never sends it).
- **Character limit is weighted, not `len(text)`.** Every `http://` or `https://` URL counts as 23 characters
  regardless of its actual length, and CJK characters and emoji count as 2. `x_length()` in `morning_posts.py`
  implements this weighting.
- **One-click prefilled replies.** X supports `https://x.com/intent/tweet?in_reply_to=<id>&text=<draft>`, so reply
  alert emails can give you a link that opens X with the suggested reply already filled in for review.

## Bluesky (AT Protocol API and web composer)

- **`public.api.bsky.app` returns HTTP 403 on `app.bsky.feed.searchPosts`.** Use `public.api.bsky.app` for
  `resolveHandle`, `getAuthorFeed`, `getPostThread`, and `getQuotes`, and switch to `https://api.bsky.app/xrpc` for
  `searchPosts` (it still answers without auth).
- **`since` fails alongside `q="*"` on `searchPosts` (HTTP 400 `InvalidRequest`).** Fetch the latest 100 matching
  posts and filter by timestamp locally.
- **Limit is 300 graphemes, not 300 UTF-8 bytes or code points.** Normalize to NFC and count grapheme clusters
  (`grapheme_length()` in `morning_posts.py`).
- **Straight vs. curly apostrophe in `"What's up?"`.** Match `^What.s up\?$` so UI typography tweaks do not break
  the composer opener.
- **The `+` (add thread post) button has inconsistent accessible names.** Check accessible name first, then
  `aria-label` containing both `add` and `post`, then fall back to the button immediately to the right of the
  composer's language button.

## Edge, CDP, and unattended scheduled runs (Windows)

- **Windows occlusion throttling stalls hidden browser tabs.** When a scheduled task runs while the screen is locked
  or a laptop lid is shut, Edge pauses rendering and Playwright editor waits time out. Always launch the automation
  browser with:
  ```text
  --disable-features=CalculateNativeWinOcclusion
  --disable-backgrounding-occluded-windows
  --disable-renderer-backgrounding
  --disable-background-timer-throttling
  ```
- **Never call `browser.close()` after `connect_over_cdp()`.** Closing the Playwright browser handle closes the tabs
  the reviewer needs to read. Let the `with sync_playwright()` block exit cleanly while the detached Edge stays open.
- **Wait for cloud sync before running on a second machine.** If your queue folder syncs to a secondary machine that
  runs the early-morning fill, a fill triggered right after an edit on your main PC can read stale queue files until
  sync catches up.
- **Windowless `pythonw` tasks hide crashes.** Wrap `main()` in a top-level `try/except` that writes the full
  traceback to `logs/` before re-raising.
- **Clipboard contention.** Clipboard managers (such as Ditto) briefly lock the Windows clipboard. Retry
  `OpenClipboard` a few times with short sleeps rather than failing on the first try.

## YouTube Data API v3

- **Quota math (10,000 units/day, resets midnight Pacific):**
  - `videos.insert` (Short upload): **1,600 units**
  - `commentThreads.insert` (post channel comment): **50 units**
  - `commentThreads.list`: **1 unit per page** (up to 100 threads)
  - `videos.list`: **1 unit per 50 video IDs**
  - Avoid `search.list` (100 units per call).
- **OAuth "Testing" mode expires refresh tokens after 7 days (`invalid_grant`).** In Google Cloud Console, either
  publish the OAuth consent screen (if eligible) or expect to delete the cached token and re-consent weekly.
- **Scheduled Shorts upload as `private` with `publishAt`.** YouTube rejects channel comments on private videos, so
  `upload_short.py` marks `"comment_pending": true` in `logs/youtube_shorts.json`. Run `upload_short.py --post-pending`
  on a schedule after publish time to post the comment once `privacyStatus` flips to `public`.
- **Two things the API cannot do for Shorts:** setting a Short's **"related video"** link and **pinning** a comment
  are both YouTube Studio UI-only.
- **Plain HTTP fetches on `youtube.com/watch` return no useful title/status.** Use
  `https://www.youtube.com/oembed?url=<watch-url>&format=json` to verify links and read titles cleanly.
- **Held-for-review comments stay invisible until approved in Studio.** Query `commentThreads.list` across all three
  `moderationStatus` values (`published`, `heldForReview`, `likelySpam`) so legitimate comments caught by YouTube's
  filter do not vanish unnoticed.

## Headless LLM reply drafting

- **Isolate the CLI working directory and settings.** When calling a coding-agent CLI (such as `claude -p`) from an
  hourly scheduled task, run it from a neutral folder (`SOCIAL_APP_DIR`), disable session persistence and user hooks,
  and pass `--tools ""` so untrusted social comments can never trigger local tools.
- **Expect CLI auth to expire.** Detect auth/401 errors in `stderr`, still send the alert email without drafts so
  replies are never silently dropped, and optionally fire a once-a-day reminder to re-authenticate.
