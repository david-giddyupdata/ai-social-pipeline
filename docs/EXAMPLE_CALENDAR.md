> **Real planning example (scrubbed of private IDs and local paths):** copied and scrubbed from a real 48-video tutorial calendar by build_repo.py to show how daily X/Bluesky posts, Mon/Wed/Fri LinkedIn groupings, and weekly YouTube Shorts line up.

# The 48 Tableau videos: posting calendar to 2027-02-08

Status: draft for the reviewer's review (written 2026-12-03). The queue (`queue/queue.csv`) follows this file.

## Rules (the reviewer, 2026-12-03)

- **X and Bluesky:** one video per workday, alternating Journey 2 and Journey 1 as the queue already does. No posts on
  Dec 24, Dec 25 or Jan 1. That puts video 48 (Journey 1 #27, Story) on **Monday Feb 8**.
- **LinkedIn:** Mon/Wed/Fri, never back to back. Each post covers one to three videos grouped by topic, so LinkedIn
  also ends on **Monday Feb 8**. The holiday weeks have two posts each (no Dec 25, no Jan 1).
- **Feb 8 is the finale on every channel:** "That's all 48."
- **Shorts test:** Fri 12-04 (video, posted), Wed 12-09 and Mon 12-14 are Shorts; every other LinkedIn post is text.
  Score each at 7 days (impressions, members reached, comments, profile views). **Decide on 12-21:** if Shorts win,
  every LinkedIn post from Jan 4 is a Short. The holiday weeks stay text either way.
- **YouTube Shorts:** ~~every LinkedIn Short also goes to YouTube~~ Superseded 2026-12-07: **one YouTube Short every
  week, whatever the LinkedIn test decides** (table below). Each is a 9:16 Short linked to its full tutorial with
  YouTube's "related video" field. This supersedes the 5-Short pilot in `<INTERNAL_BRIEF_DOC>`
  (never started).
- **Music:** each Short gets a French horn moment (concerto, symphony solo, hunting call), using only recordings that
  are public domain, CC0 or CC BY (no share-alike). Sources: `<MUSIC_SOURCES_DOC>`.

## LinkedIn, 27 posts

J1 = Tableau Journey 1, J2 = Journey 2. "Short" = native video post; the rest are text unless the 12-21 decision
turns them into Shorts.

| # | Date | Videos | Topic (working title) | Format |
|---|---|---|---|---|
| 1 | Fri 12-04 | J1 #1-3 | Getting started: Connect, Bar Chart, Map | Short (staged) |
| 2 | Mon 12-07 | J2 #1 | Top N with a Context Filter | Text (staged) |
| 3 | Wed 12-09 | J1 #4 | Your first dashboard (soft class mention) | **Short** (text written; video to build) |
| 4 | Fri 12-11 | J2 #2 | Top N with Rank | Text (written; moved from 12-18) |
| 5 | Mon 12-14 | J1 #5-6 | Organize your fields: Groups, Hierarchies | **Short** |
| 6 | Wed 12-16 | J2 #3, #6 | Parameters: choose a field, a date reference line | Text |
| 7 | Fri 12-18 | J1 #7-8 | Color and layers: Highlight Table, Map Layers | Text |
| 8 | Mon 12-21 | J2 #4-5 | Table calculations: Compute Using, Growth Rate | Text (Growth Rate text exists) |
| 9 | Wed 12-23 | J1 #9-10 | Comparing bars: Side-by-Side, Bar-in-Bar | Text |
| 10 | Mon 12-28 | J2 #7-8 | Moving Average, Running Percentage | Text |
| 11 | Wed 12-30 | J1 #11-12 | Targets and spread: Bullet Chart, Box-and-Whisker | Text |
| 12 | Mon 01-04 | J2 #9-11 | LOD week: Explained, FIXED Measure, FIXED Dimension | Short if they win |
| 13 | Wed 01-06 | J1 #13-14 | Time: Continuous Line, Stacked Area | |
| 14 | Fri 01-08 | J2 #12-13 | Merging data: one source, Union | |
| 15 | Mon 01-11 | J1 #15 | Bars by Month of Year | |
| 16 | Wed 01-13 | J2 #14-15 | Relationships vs Joins | |
| 17 | Fri 01-15 | J1 #16-17 | Calculations: row vs aggregate, row level | |
| 18 | Mon 01-18 | J2 #16 | Data Blending | |
| 19 | Wed 01-20 | J1 #18-19 | Two measures at once: Combo Chart, Scatterplot | |
| 20 | Fri 01-22 | J2 #17-18 | Custom maps: Hex Map, Background Image | |
| 21 | Mon 01-25 | J1 #20-21 | Part to whole: Pie, Treemap | |
| 22 | Wed 01-27 | J2 #19-20 | Dashboard actions: Parameter Actions, Set Actions | |
| 23 | Fri 01-29 | J1 #22-23 | Size as the message: Packed Bubbles, Word Cloud | |
| 24 | Mon 02-01 | J2 #21 | Navigating Between Dashboards (Journey 2 done) | |
| 25 | Wed 02-03 | J1 #24 | Histogram | |
| 26 | Fri 02-05 | J1 #25 | Dashboard Formatting | |
| 27 | Mon 02-08 | J1 #26-27 | Dashboard Actions and Story: **that's all 48** | Finale |

Checked 2026-12-03 by script: 27 posts cover J1 #1-27 and J2 #1-21 exactly once each, all on Mon/Wed/Fri, none on
back-to-back days.

## YouTube Shorts, one a week (the reviewer, 2026-12-07)

One Short a week, decoupled from the LinkedIn test: about five a month is the cadence that lifts views of the long
videos (`README.md`). From 12-21 each Short covers that week's **Monday LinkedIn topic** and publishes Monday
07:00 CT, so if LinkedIn switches to Shorts (or to the reviewer's hybrid: Monday Short, Wed/Fri text) on 12-21, the same
build posts there too, cut 4:5. If a topic animates badly, the agent swaps in the same week's Wed or Fri topic and notes it.

| # | Publish | Videos | Topic | State |
|---|---|---|---|---|
| 1 | Fri 12-04 | J1 #1-3 | Getting started | Public (<VIDEO_ID>) |
| 2 | Wed 12-09 | J1 #4 | Your first dashboard | Scheduled (<VIDEO_ID>) |
| 3 | Mon 12-14 | J1 #5-6 | Organize your fields | Scheduled (<VIDEO_ID>) |
| 4 | Mon 12-21 | J2 #4-5 | Table calculations: Compute Using, Growth Rate | To build; approve by Wed 12-16 |
| 5 | Mon 12-28 | J2 #7-8 | Moving Average, Running Percentage | To build; approve by Wed 12-23 |
| 6 | Mon 01-04 | J2 #9-11 | LOD: Explained, FIXED Measure, FIXED Dimension | To build |
| 7 | Mon 01-11 | J1 #15 | Bars by Month of Year | To build |
| 8 | Mon 01-18 | J2 #16 | Data Blending | To build |
| 9 | Mon 01-25 | J1 #20-21 | Part to whole: Pie, Treemap | To build |
| 10 | Mon 02-01 | J2 #21 | Navigating Between Dashboards | To build |
| 11 | Mon 02-08 | J1 #26-27 | Dashboard Actions and Story: that's all 48 | To build |

Build days, review dates and the 12-21 storyboard: `EXAMPLE_SHORTS_PLAN.md` (builds start Thu 12-10).

Each Short, the way the first three were made: built in `<VIDEOS_DIR>/<project>` (Remotion),
30-45 s, on-screen text with no voice, real data, a French horn moment (`<MUSIC_SOURCES_DOC>`), music credit
on the end card. Cut 9:16 for YouTube ("Full tutorial linked below") and 4:5 for LinkedIn when it posts there.
A spec in `shorts/<name>.json`, then `tools/upload_short.py` schedules it with the channel comment. The related-video
link is set by hand in YouTube Studio (the API can't). The reviewer approves each cut by the Wednesday before it publishes.

## X and Bluesky, 48 workdays

The queue's pattern continues: J2 #n, then J1 #n, alternating, from 12-02 (J2 #1) to 01-29 (J2 #21 and J1 #21), then
J1 #22-27 on 02-01 to 02-08 (Feb 1, 2, 3, 4, 5, 8). Rows exist through 12-15; the rest are written in weekly batches.

## Open

- Music sources: search running 2026-12-03 (`<MUSIC_SOURCES_DOC>`).
- The 12-09 Short must be built and approved by Mon 12-07 so the Wed 04:30 fill can stage it.
