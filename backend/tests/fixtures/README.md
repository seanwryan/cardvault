# CardVault test fixtures

## Synthetic fixtures (safe to publish)

These files are **fully synthetic** demo data for CardVault automated tests:

- `synthetic_demo_basketball_checklist.xlsx` — multi-sheet checklist workbook (Base, Autographs, Inserts, Full Checklist, Teams) with **fictional player and team names only**.
- `synthetic_demo_master_card_list.txt` — companion master-list text. Athlete lines are fictional. Parallel/version labels mirror common checklist *shapes* (for parser coverage) and are not personal collection records.

They mimic the *structure* of a basketball checklist (section titles, count labels, card-number prefix patterns, blank-row rhythm) without copying real player/team cells from any third-party product list.

## Third-party Topps / NBA Hoops fixtures (do not publish)

Local copies of original third-party Topps / NBA Hoops checklist materials (for example `2025-26-Topps-NBA-Hoops-Basketball-Checklist.xlsx` or `2025-26-Topps-NBA-Hoops-Master-Card-List.txt`), if present in this directory, are **third-party content with unclear redistribution terms**.

**Do not commit, upload, or otherwise publish those original files.** They are listed in the repository root `.gitignore`. Prefer the synthetic fixtures above for CI and shared repositories.
