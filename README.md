# Internship Board

Find year-round internships across industries, including programs that explicitly accept applicants under 18. Role names link to official listings or application instructions.

[General internships](GENERAL.md) · [Under 18](UNDER-18.md)


## How the board stays current

GitHub Actions is scheduled daily at 10:23 UTC and can also be run from **Actions → Refresh internships → Run workflow**. The updater discovers new internships and co-ops on enrolled employer boards and removes roles when a successful refresh shows they have been delisted. When an employer feed is unavailable, the board keeps its last known listings and flags them for rechecking.

The board covers the employers in [sources.json](data/sources.json) and the programs in [programs.json](data/programs.json). The initial verified youth programs are in the United States. Verified youth entries come from reviewed official sources. The updater removes reviewed entries after their deadline or review date, keeping the listed date through the end of the calendar day worldwide. The official posting controls the exact closing time.

## Contribute

[Suggest a listing or a correction](../../issues/new/choose) with an official link, location, and deadline. To nominate a program for the under-18 section, include the published age requirement and when it applies. Upcoming programs without an exact deadline need a review date.

To contribute by pull request, edit [programs.json](data/programs.json) or [sources.json](data/sources.json) and regenerate the tables with Python 3.10 or later.

```sh
python3 scripts/refresh.py --offline
```

Omit `--offline` to refresh public Greenhouse, Lever, and Ashby feeds locally. The script uses Python's standard library. If GitHub pauses the schedule after 60 days of inactivity, re-enable the workflow from the Actions tab. [GitHub schedule documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
