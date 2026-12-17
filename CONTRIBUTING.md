# Contributing

[Suggest a listing or a correction](../../issues/new/choose) with an official link, location and deadline. For the under-18 page, include the published age or school-year requirement and when it applies. Programs without an exact deadline need an `application_note` describing availability and a `review_by` date.

The under-18 software section lists one program per employer. Look for actual development work on the official page, such as building and testing an app. Set the field to `Software development` and use the applicable `format` value (`internship`, `work-experience` or `apprenticeship`). Use `minimum_age` for a stated age or `school_eligibility` for an explicitly eligible school year or school stage. Link separate eligibility evidence in `eligibility_url` where needed. Confirm the application status on the official page and revisit rolling or recurring programs before their review date.

Free online job simulations (self-paced company tasks on sites such as Forage or Springpod) use the `simulation` format and `"remote": true`. They are listed in their own section, never mixed with real placements, and also one per company. Use the platform's age rule as `minimum_age` (Forage is 16+) or `school_eligibility` when the program is open to school students in general. Give a `review_by` date no later than when the simulation's listing ends.

## How the board updates

A GitHub Action runs daily at 10:23 UTC (or manually from **Actions → Refresh internships → Run workflow**). It reads the employer boards in [`data/sources.json`](data/sources.json) and the reviewed programs in [`data/programs.json`](data/programs.json), then rewrites `README.md`, `UNDER-18.md` and `site/data.json` and publishes the [website](https://kostis500.github.io/internship-board/) from `site/` to GitHub Pages.

The refresh checks public Greenhouse, Lever, Ashby and SmartRecruiters feeds. It matches internship titles in several languages and checks employment type when the feed provides it. Roles disappear when the employer delists them, and programs disappear after their deadline or review date. If a board can't be reached, its last known roles stay up, marked "recheck posting".

When adding an employer, find its board through the official careers site and check that at least one current internship has an active application. Search by sector and location, including local terms such as *Praktikum*, *stagiaire* and *estágio*. Add the employer feed so future openings are picked up automatically.

## Editing by pull request

Edit the JSON files, then regenerate with Python 3.10+ (standard library only):

```sh
python3 scripts/refresh.py            # fetch employer boards and rebuild
python3 scripts/refresh.py --offline  # rebuild from the cached feeds only
```

To preview the website, run `python3 -m http.server -d site` and open http://localhost:8000.

GitHub pauses scheduled workflows after 60 days without repository activity. Re-enable it from the Actions tab if that happens.
