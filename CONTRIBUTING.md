# Contributing

[Suggest a listing or a correction](../../issues/new/choose) with an official link, location and deadline. For the under-18 page, include the published age requirement and when it applies. Programs without an exact deadline need a `review_by` date.

## How the board updates

A GitHub Action runs daily at 10:23 UTC (or manually from **Actions → Refresh internships → Run workflow**). It reads the employer boards in [`data/sources.json`](data/sources.json) (public Greenhouse, Lever and Ashby feeds) and the reviewed programs in [`data/programs.json`](data/programs.json), then rewrites `README.md` and `UNDER-18.md`. Roles disappear when the employer delists them; programs disappear after their deadline or review date. If a board can't be reached, its last known roles stay up, marked "recheck posting".

## Editing by pull request

Edit the JSON files, then regenerate with Python 3.10+ (standard library only):

```sh
python3 scripts/refresh.py            # fetch employer boards and rebuild
python3 scripts/refresh.py --offline  # rebuild from the cached feeds only
```

GitHub pauses scheduled workflows after 60 days without repository activity. Re-enable it from the Actions tab if that happens.
