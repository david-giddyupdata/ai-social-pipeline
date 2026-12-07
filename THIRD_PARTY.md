# Third-party material

Everything in this repository was written by GiddyUp Data LLC and is licensed under the MIT license in [`LICENSE`](LICENSE).
No third-party code, fonts, audio, video, or brand assets are vendored into this repository.

## Packages you install yourself (`requirements.txt`)

| Package | Typical license | Used by | Notes |
|---|---|---|---|
| Playwright (`playwright`) | Apache-2.0 | `tools/morning_posts.py`, `tools/linkedin_compose.py` | Optional; needed only for browser composer fills |
| `google-api-python-client` | Apache-2.0 | `tools/upload_short.py`, `tools/youtube_comment_alert.py` | Optional; official YouTube Data API v3 client |
| `google-auth`, `google-auth-oauthlib` | Apache-2.0 | `tools/config.py` | Optional; OAuth 2.0 desktop sign-in for YouTube |
| `boto3` | Apache-2.0 | `tools/social_reply_alert.py` | Optional; only if you enable AWS End User Messaging SMS alerts |

`tools/morning_posts.py review`, `tools/morning_posts.py fill --dry-run`, `tools/social_reply_alert.py` (Bluesky
monitoring), `tools/upload_short.py --dry-run`, and `build_repo.py` use Python's standard library only.

## Platforms and services you use under their own terms

- **Bluesky / AT Protocol** (Bluesky's terms). Public AppView endpoints (`public.api.bsky.app`, `api.bsky.app`) are
  official and unauthenticated for read-only monitoring.
- **YouTube Data API v3** (Google API Services User Data Policy and YouTube API Services Terms of Service).
- **X** (X Terms of Service). Browser-fill automation is subject to X's platform terms; check them before use.
- **LinkedIn** (LinkedIn User Agreement). Automating LinkedIn's web interface can breach its User Agreement even when
  a human clicks Post. See `README.md` before enabling LinkedIn browser fills.
- **Microsoft Edge / Chromium** (Microsoft / Chromium terms). Used only when running local CDP composer fills.
- **Anthropic Claude CLI** or any other LLM CLI you configure in `SOCIAL_DRAFT_CLI` (each provider's own terms).
- **Ditto** (optional Windows clipboard manager mentioned in comments; GPL-3.0, installed separately by the user).
