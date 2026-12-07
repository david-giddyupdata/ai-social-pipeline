"""
Open the LinkedIn post composer, fill in a prepared post, and stop. The reviewer reviews it and clicks Post himself.

Nothing here clicks Post. The script drives a separate Edge profile (outside cloud-synced folders) that stays signed in to
LinkedIn, so the first run asks the reviewer to sign in once; later runs go straight to the composer.

Usage:
    python -X utf8 tools/linkedin_compose.py --text-file queue/<date>/<post>.post.txt
    python -X utf8 tools/linkedin_compose.py --text-file <file> --company-admin-url <url>

The text file holds the post exactly as it should appear: one line per line, blank lines between paragraphs.
--company-admin-url opens a company page's admin view instead of the personal feed (its composer is opened the
same way, with the page's "Create" or "Start a post" button).

The browser stays open after the fill; the script ends when the reviewer closes that window.
"""

# Standard library
import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

# Typing
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import config as cfg  # noqa: E402

PROFILE = Path(os.environ.get("SOCIAL_BROWSER_PROFILE", cfg.APP_DIR / "browser-profile"))
LOGS = ROOT / "logs"
FEED = "https://www.linkedin.com/feed/"
SIGNIN_WAIT_S = 600  # default; --signin-wait-min overrides


def composer_button(page: Any):
    """Return the locator for the button that opens the post composer."""
    # On the 2026 feed "Start a post" is not an ARIA button, so match any clickable element by its text.
    return page.locator("button, [role=button], a").filter(
        has_text=re.compile(r"^\s*(Start a post|Create a post|Create)\s*$", re.I)).first


def wait_for_signin(page: Any, target: str, wait_s: int) -> None:
    """
    Wait until the composer button shows, giving the reviewer time to sign in if needed.

    The composer button is the signed-in signal: URL checks missed a completed sign-in (2026-12-01).

    Args:
        page: The browser page
        target: The URL to return to once signed in
        wait_s: How long to wait for the sign-in, in seconds
    """
    try:
        composer_button(page).wait_for(timeout=15000)
        return
    except Exception:
        pass
    print(f"Sign in to LinkedIn in the Edge window (waiting up to {wait_s // 60} minutes)...", flush=True)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        time.sleep(5)
        try:
            page = page.context.pages[-1]
            if "linkedin.com" in page.url and "/feed" not in page.url and "/company/" not in page.url                     and not any(k in page.url for k in ("/login", "/checkpoint", "/uas/", "/authwall")):
                page.goto(target)
            if composer_button(page).count() > 0:
                return
        except Exception:  # page navigating
            continue
    sys.exit("Not signed in in time; run the script again.")


def open_composer(page: Any) -> None:
    """
    Click the button that opens the post composer.

    Args:
        page: A signed-in LinkedIn feed or company admin page
    """
    names = re.compile(r"^(Start a post|Create a post|Create)\b", re.I)
    button = page.get_by_role("button", name=names).first
    button.wait_for(timeout=20000)
    button.click()
    # Company admin "Create" opens a menu; pick "Start a post" if it appears.
    menu_item = page.get_by_role("menuitem", name=re.compile(r"Start a post", re.I))
    try:
        menu_item.first.click(timeout=3000)
    except Exception:
        pass


def fill(page: Any, text: str) -> str:
    """
    Type the post into the composer, line by line, and return what the editor now holds.

    Args:
        page: The page with the composer open
        text: The post text

    Returns:
        The editor's text after filling
    """
    # 2026 composer: a ProseMirror editor at /sharing/compose, not inside a dialog.
    editor = page.locator("[contenteditable='true'][role='textbox']").first
    editor.wait_for(timeout=20000)
    editor.click()
    lines = text.rstrip("\n").split("\n")
    for i, line in enumerate(lines):
        if line:
            page.keyboard.insert_text(line)
        if i < len(lines) - 1:
            # A line ending in a hashtag or mention leaves a suggestion list open, and Enter would pick from it.
            # A trailing space closes the list (Escape could close the whole composer instead).
            if line.split(" ")[-1].startswith(("#", "@")):
                page.keyboard.insert_text(" ")
            page.keyboard.press("Enter")
    return editor.inner_text()


def normalise(s: str) -> str:
    """Collapse whitespace so typed and expected text compare fairly."""
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    """Open the composer, fill it, check the result, and keep the window open for the reviewer."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text-file", required=True, type=Path)
    ap.add_argument("--company-admin-url", help="A company page admin URL, to post as the page")
    ap.add_argument("--cdp", help="Attach to an Edge already running with this debug URL "
                    "(e.g. http://127.0.0.1:<BROWSER_DEBUG_PORT>) instead of launching one; the window stays open afterwards")
    ap.add_argument("--signin-wait-min", type=int, default=SIGNIN_WAIT_S // 60,
                    help="Minutes to wait for a first-time sign-in (default 10)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print the target URL and post preview without launching a browser")
    args = ap.parse_args()

    text = args.text_file.read_text(encoding="utf-8")
    target = args.company_admin_url or FEED
    if args.dry_run:
        print(f"DRY RUN: target={target}")
        print(f"Profile: {PROFILE}  CDP: {args.cdp or 'launch new Edge'}")
        print(f"Text ({len(text)} chars):\n{text.rstrip()}")
        print("\nNo browser launched; real runs fill the composer and stop before Post.")
        return

    from playwright.sync_api import sync_playwright

    PROFILE.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        if args.cdp:
            browser = p.chromium.connect_over_cdp(args.cdp)
            ctx = browser.contexts[0]
            page = next((pg for pg in ctx.pages if "linkedin.com" in pg.url), None) or ctx.new_page()
            page.bring_to_front()
        else:
            ctx = p.chromium.launch_persistent_context(
                str(PROFILE), channel="msedge", headless=False, no_viewport=True,
                args=["--start-maximized"])
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(target)
        wait_for_signin(page, target, args.signin_wait_min * 60)
        open_composer(page)
        got = fill(page, text)

        # Link previews and hashtag pills change the text slightly; compare with whitespace collapsed.
        ok = normalise(text) == normalise(got)
        shot = LOGS / f"linkedin_compose_{datetime.now():%Y%m%d_%H%M%S}.png"
        page.screenshot(path=str(shot))
        print(f"Filled {len(text)} characters. Matches the file: {'yes' if ok else 'NO, check the post before posting'}")
        print(f"Screenshot: {shot}")
        print("Review the post in the Edge window and click Post yourself.", flush=True)
        if not args.cdp:
            try:
                ctx.wait_for_event("close", timeout=0)
            except Exception:
                pass


if __name__ == "__main__":
    main()
