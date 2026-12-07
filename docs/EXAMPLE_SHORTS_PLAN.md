> **Real planning example (scrubbed of private IDs and local paths):** copied and scrubbed from a real weekly YouTube Shorts production plan by build_repo.py to show the build, approval, and scheduling rhythm.

# YouTube Shorts: plan (one a week to 2027-02-08)

Status: plan only (the reviewer, 2026-12-07: no build before Thu 12-10, no credits). Calendar: `EXAMPLE_CALENDAR.md`,
"YouTube Shorts, one a week".

## Rhythm

| Step | When | Who |
|---|---|---|
| Build (one agent run, ~20-30 min; the 12-14 Short took ~20) | Thursday, 11 days before it publishes | the agent |
| Review the two cuts and the thumbnail | by the Wednesday before | the reviewer |
| Schedule on YouTube (`tools/upload_short.py shorts/<name>.json`) | on approval | the agent |
| Set the related-video link in YouTube Studio (no API for it) | after upload | the reviewer or the agent in the <BROWSER_DEBUG_PORT> Edge |
| Publishes | Monday 07:00 CT, channel comment with the tutorial links | automatic |

| Short | Build | Approve by | Publishes |
|---|---|---|---|
| 4. Table calculations (J2 #4-5) | Thu 12-10 | Wed 12-16 | Mon 12-21 |
| 5. Moving Average, Running % (J2 #7-8) | Thu 12-17 | Wed 12-23 | Mon 12-28 |
| 6. LOD (J2 #9-11) | Thu 12-24 → move to Tue 12-22 (holiday) | Wed 12-30 | Mon 01-04 |
| 7. Bars by Month of Year (J1 #15) | Thu 12-31 → Tue 12-29 | Wed 01-06 | Mon 01-11 |
| 8. Data Blending (J2 #16) | Thu 01-07 | Wed 01-13 | Mon 01-18 |
| 9. Pie, Treemap (J1 #20-21) | Thu 01-14 | Wed 01-20 | Mon 01-25 |
| 10. Navigating Between Dashboards (J2 #21) | Thu 01-21 | Wed 01-27 | Mon 02-01 |
| 11. Dashboard Actions, Story: that's all 48 (J1 #26-27) | Thu 01-28 | Wed 02-03 | Mon 02-08 |

If LinkedIn adopts Shorts or the hybrid on 12-21, the same build adds a 4:5 cut for that Monday's LinkedIn post (no
extra build).

## Every build, the same way

- Project `<VIDEOS_DIR>/<project>` (Remotion + three.js). New `<Name>Main.tsx` / `<Name>3D.tsx`,
  registered in `Root.tsx`; old comps untouched. Pattern and checks: `<SHORT_BUILD_LOG>`.
- 30-45 s, on-screen text, no voice. Hook (4 s), one scene per tutorial (3D explainer, then a cropped clip of the real
  footage), end card. 9:16 for YouTube ("Full tutorial linked below", music credit on the end card); 4:5 only if
  LinkedIn takes it ("Links in the first comment").
- Real data only, every number on screen traced in `data/facts_<name>.json` against the source workbook.
- Footage from the external video pipeline raw takes in `<VIDEOS_DIR>/<project>`, cropped to drop the title bar, taskbar, status
  bar and any name.
- A French horn moment not used before (used: William Tell, Eroica scherzo, Brahms 1), public domain / CC0 / CC BY,
  from `../<MUSIC_SOURCES_DOC>`; licence row in `<VIDEOS_DIR>/<project>`.
- Step headlines name the technique or Tableau setting, not the practice file's fields (post rule, RULES.md).
- Upload spec `shorts/<name>.json` like `organize.json`, with publish_at set; nothing uploads before the reviewer approves.

Checks (all must pass before the reviewer sees it): both cuts the same length; -16 LUFS integrated, true peak <= -1.5 dBFS;
1-fps contact sheet with nothing off frame, no label covering what it labels, no blank beat; footage crops clean;
every number traced; horn audible in the first 3 s or at a marked moment; thumbnail written; old comps not re-rendered.

## Short 4 (Mon 12-21): "Same Percent of Total, different answers"

Matches the 12-21 LinkedIn text post (problem / why / fix), so the two land together.

| Time | Scene | On screen |
|---|---|---|
| 0-4 s | Hook | "Same Percent of Total. Three different answers." |
| 4-20 s | Compute Using: a 3D grid of sub-categories by year; the 100% sweep runs across a row, down a column, then inside one pane | Across: Chairs 23.82% · Down: 16.19% · Pane (down): 49.33% of Furniture. Then footage of the Edit Table Calculation dialog |
| 20-34 s | Growth rates: 3D quarterly bars; one arrow steps back four quarters (year over year), another steps back one (percent difference) | "Same calculation. Only Compute Using differs." Trap beat: the last bar (July and August only) drops: "Partial quarter? Check before you explain a drop." |
| 34-38 s | End card | Both tutorial titles, "Full tutorials linked below", music credit |

- Data: `<ARTICLES_DIR>/tableau-journey-2-compute-using.json` (Superstore percentages)
  and `tableau-journey-2-growth-rate.json` (MonthlySummary quarters since Jan 2020; Q3 2024 holds July and August).
  Verify the growth bars against MonthlySummary.xlsx (Tableau Journey 1 Class Assets) and the percentages against
  Sample - Superstore if it's on disk; say which couldn't be checked.
- Footage: the Compute Using take (tj204* runs; confirm from run metadata). The stopped 12-07 build had already
  found its clip times: across 68.6-73.1 s, down 73.2-77.5 s, Pane (down) 77.6-82.2 s (raw take, to re-confirm).
  Growth Rate: the tj205* take, the moment the two rate charts appear.
- Spec: `shorts/tablecalc.json`, publish_at 2026-12-21T07:00:00-06:00, both tutorial links, playlist
  <PLAYLIST_ID>, practice files, music credit.
- Outputs: `out/tableau_tablecalc_vertical_r1.mp4`, `out/tablecalc_thumb.png` (plus `tableau_tablecalc_r1.mp4` 4:5
  only if LinkedIn takes Shorts on 12-21).
