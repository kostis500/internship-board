# Internship Board

Find year-round internships across industries, including programs that explicitly accept applicants under 18. Role names link to official listings or application instructions.

[Under 18](#verified-under-18-internships) · [General internships](#general-internships) · [Employer feeds](#employer-feed-listings) · [Suggest a listing](../../issues/new/choose)

<!-- internships:start -->

## Verified under-18 internships

These programs publish age requirements that include students under 18. Check the linked posting for all eligibility rules.

| Organization | Internship | Field | Location | Season | Ages | Deadline or status | Eligibility notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| YMCA of San Francisco | [Paid Spring Internships](https://www.sfusd.edu/announcements/2026-11-28-application-open-paid-spring-internships) | Recreation &amp; community | San Francisco, CA, USA | Spring 2027 | 16+ | 2027-01-03 | High school students; paid |
| Kaiser Permanente | [KP LAUNCH High School Internship](https://kplaunch.kaiserpermanente.org/high-school-program/) | Healthcare administration | Northern California, USA | Summer 2027 | 16–19 | 2027-01-08 | Age by June 1; Northern California service-area residency required; paid |
| Georgia Tech Research Institute | [STEM@GTRI High School Summer Internship](https://gtri.gatech.edu/stem/high-school-summer-internship) | Science &amp; engineering | Georgia, USA | Summer 2027 | 16+ | 2027-01-24 | Georgia high school students; see age cutoff dates and pre-application instructions; paid |
| Stanford Compression Forum | [SHTEM High School Internship](https://compression.stanford.edu/outreach/shtem-summer-internships-high-schoolers) | Research &amp; engineering | Stanford, CA, USA | Summer 2027 | 14+ | 2027-02-21 | Age by June 20; current grades 11–12; application fee and tuition with aid available |
| Smithsonian National Museum of Natural History | [Summer High School Internship](https://naturalhistory.si.edu/education/youth-programs/high-school-internship-program) | Museums &amp; science | Washington, DC, USA | Summer 2027 | 14–18 | Opens mid-January; check official page | Grades 9–11; DC-area commute required; stipend |

## General internships

| Organization | Internship | Field | Location | Season | Ages | Deadline or status |
| --- | --- | --- | --- | --- | --- | --- |
| CERN | [Summer Student Programme](https://careers.cern/jobs/cern-summer-student-programme-2026-member-and-non-member-state) | Science &amp; engineering | Geneva, Switzerland | Summer 2027 | Age not specified | 2027-01-21 |
| Whitney Museum of American Art | [Communications Internship](https://whitneymuseumofamericanart.applytojob.com/apply/2YGkJMSxH5) | Communications | New York, NY, USA | Summer 2027 | Age not specified | 2027-02-01 |
| National Gallery of Art | [Summer Internship Program](https://www.nga.gov/employment-opportunities/summer-internships) | Arts &amp; museums | Washington, DC, USA | Summer 2027 | Age not specified | 2027-02-12 |
| Smithsonian Environmental Research Center | [Summer Research Internships](https://serc.si.edu/internships/opportunities/2027-summer-internships) | Environmental science | Edgewater, MD / San Francisco, CA, USA | Summer 2027 | Age not specified | 2027-02-15 |

## Employer feed listings

Newest discoveries appear first. See the employer posting for eligibility and closing dates.

The first employer feed refresh is pending.

No current listings in this section.

<!-- internships:end -->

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
