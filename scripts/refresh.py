"""Refresh the internship tables from public employer feeds and reviewed programs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/feed-cache.json"
START = "<!-- internships:start -->"
END = "<!-- internships:end -->"
INTERNSHIP = re.compile(
    r"(?<![\w-])intern(?:s|ships?)?(?![\w-])|\bco[- ]?op\b", re.IGNORECASE
)
NOT_A_ROLE = re.compile(r"\binterested in\b|\btalent (?:pool|community)\b", re.IGNORECASE)
HIGH_SCHOOL = re.compile(r"\bhigh[- ]school\b", re.IGNORECASE)
NEW_DAYS = 7
FIELD_ORDER = [
    "Technology & AI",
    "Finance & trading",
    "Space, hardware & robotics",
    "Transportation",
    "Health & biotech",
    "Energy",
    "Games & media",
]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_json(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "InternshipBoard/1.0"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def official_link(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError(f"Expected a public HTTPS URL, got {url!r}")
    return quote(url, safe=":/?#[]@!$&'*+,;=%~")


def lever_postings(board):
    page_size = 100
    offset = 0
    while True:
        page_url = f"https://api.lever.co/v0/postings/{board}?mode=json&limit={page_size}&skip={offset}"
        page = get_json(page_url)
        if not isinstance(page, list):
            raise ValueError("Invalid Lever postings list")
        yield from page
        if len(page) < page_size:
            return
        offset += len(page)


def fetch(source, previous, today):
    board = quote(source["board"], safe="")
    provider = source["provider"]
    if provider == "greenhouse":
        postings = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")["jobs"]
    elif provider == "ashby":
        postings = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]
    elif provider == "lever":
        postings = list(lever_postings(board))
    else:
        raise ValueError(f"Unknown provider {provider!r}")
    if not isinstance(postings, list):
        raise ValueError("Expected a postings list")

    existing = {job["id"]: job["first_seen"] for job in previous.get("jobs", [])}
    jobs = {}
    for posting in postings:
        if provider == "greenhouse":
            title, url = posting["title"], posting["absolute_url"]
            location = (posting.get("location") or {}).get("name")
        elif provider == "ashby":
            if posting.get("isListed") is False:
                continue
            title, url, location = posting["title"], posting["jobUrl"], posting.get("location")
        else:
            title, url = posting["text"], posting["hostedUrl"]
            location = (posting.get("categories") or {}).get("location")

        if not INTERNSHIP.search(title) or NOT_A_ROLE.search(title):
            continue
        url = official_link(url)
        identifier = str(posting.get("id") or url)
        jobs[identifier] = {
            "id": identifier,
            "organization": source["organization"],
            "title": " ".join(unescape(title).split()),
            "field": source["field"],
            "location": " ".join((location or "See posting").split()),
            "url": url,
            "first_seen": existing.get(identifier, today.isoformat()),
        }
    since = previous.get("since") or min(existing.values(), default=today.isoformat())
    return {"since": since, "jobs": sorted(jobs.values(), key=lambda job: job["id"])}


def sync_sources(sources, cache, today):
    def sync(source):
        key = f'{source["provider"]}/{source["board"]}'
        previous = cache.get(key, {})
        try:
            return key, fetch(source, previous, today)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"{key}: {error}")
            return key, {**previous, "jobs": previous.get("jobs", []), "unavailable": True}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(sync, sources))


def current_programs(programs, today):
    for program in programs:
        expires = program.get("deadline") or program.get("review_by")
        if expires is None:
            raise ValueError(f'{program["title"]} needs a deadline or review_by date')
        official_link(program["url"])
        if today <= date.fromisoformat(expires):
            yield program


def cell(value):
    text = escape(" ".join(str(value).split()))
    for markup in "\\|`*_[]~":
        text = text.replace(markup, f"&#{ord(markup)};")
    return text


def link(text, url):
    return f"[{cell(text)}]({official_link(url)})"


def anchor(heading):
    """GitHub's heading anchor for a plain-text heading."""
    slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
    return "#" + slug


def table(columns, rows, empty="No current listings in this section."):
    if not rows:
        return empty + "\n"
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def deadline_cell(job, today):
    deadline = job.get("deadline")
    if not deadline:
        return cell(job["application_note"])
    days = (date.fromisoformat(deadline) - today).days
    left = "closes today" if days == 0 else "1 day left" if days == 1 else f"{days} days left"
    when = date.fromisoformat(deadline).strftime("%b %-d, %Y")
    return f"**{when}**<br>{left}" if days <= 14 else f"{when}<br>{left}"


def age_range(job):
    age = job.get("minimum_age")
    if age is None:
        return "Not specified"
    if job.get("maximum_age") is None:
        return f"{age}+"
    return f'{age}–{job["maximum_age"]}'


def program_row(job, today, verified):
    row = [
        cell(job["organization"]),
        link(job["title"], job["url"]),
        cell(job["field"]),
        cell(job["location"]),
        cell(job["season"]),
        age_range(job),
        deadline_cell(job, today),
    ]
    if verified:
        row.append(cell(job["details"]))
    return row


def feed_roles(cache, fields, today):
    """Merge feed postings that share an employer and title into one role."""
    roles = {}
    for key, feed in cache.items():
        unavailable = feed.get("unavailable", False)
        since = feed.get("since", "0000-00-00")
        for job in feed["jobs"]:
            title = job["title"]
            role = roles.setdefault((job["organization"], title.casefold()), {
                "organization": job["organization"],
                "title": title,
                "field": fields.get(key, job["field"]),
                "postings": [],
                "first_seen": job["first_seen"],
                "new": False,
                "unavailable": unavailable,
            })
            if any(posting["url"] == job["url"] for posting in role["postings"]):
                continue
            role["postings"].append(job)
            role["first_seen"] = max(role["first_seen"], job["first_seen"])
            fresh = job["first_seen"] > since and (today - date.fromisoformat(job["first_seen"])).days < NEW_DAYS
            role["new"] = role["new"] or fresh
    return list(roles.values())


def role_row(role):
    postings = sorted(role["postings"], key=lambda job: job["location"])
    title = link(role["title"], postings[0]["url"])
    if role["new"]:
        title += " **New**"
    if role["unavailable"]:
        title += " (recheck posting)"
    if len(postings) == 1:
        where = cell(postings[0]["location"])
    else:
        where = " · ".join(link(job["location"], job["url"]) for job in postings)
    return [cell(role["organization"]), title, where, cell(role["first_seen"])]


def render(programs, cache, sources, today):
    fields = {f'{source["provider"]}/{source["board"]}': source["field"] for source in sources}
    youth, general = [], []
    for job in sorted(programs, key=lambda program: (program.get("deadline", "9999"), program["organization"])):
        verified = job.get("minimum_age", 18) < 18
        (youth if verified else general).append(program_row(job, today, verified))

    roles = feed_roles(cache, fields, today)
    organizations = {role["organization"] for role in roles}
    organizations |= {program["organization"] for program in programs if program.get("minimum_age", 18) >= 18}
    by_field = {}
    for role in roles:
        by_field.setdefault(role["field"], []).append(role)
    order = [field for field in FIELD_ORDER if field in by_field]
    order += sorted(field for field in by_field if field not in FIELD_ORDER)

    new_count = sum(role["new"] for role in roles)
    unavailable = sum(feed.get("unavailable", False) for feed in cache.values())
    summary = (
        f"**{len(roles) + len(general)} open internships** from {len(organizations)} organizations"
        f" · updated {today.strftime('%b %-d, %Y')}"
    )
    if new_count:
        summary += f" · {new_count} new this week"
    if unavailable:
        summary += f" · {unavailable} employer board{'s' if unavailable != 1 else ''} could not be reached"
    jump = " · ".join(
        [f"[Programs with deadlines]({anchor('Programs with deadlines')})"]
        + [f"[{field}]({anchor(field)}) ({len(by_field[field])})" for field in order]
    )

    columns = ["Organization", "Internship", "Field", "Location", "Season", "Ages", "Deadline"]
    sections = [
        summary,
        "",
        jump,
        "",
        "## Programs with deadlines",
        "",
        table(columns, general),
    ]
    for field in order:
        group = sorted(by_field[field], key=lambda role: (not role["new"], role["organization"], role["title"]))
        sections += [
            f"## {field}",
            "",
            f"<details><summary>Show {len(group)} internship{'s' if len(group) != 1 else ''}"
            f" from {', '.join(sorted({role['organization'] for role in group}))}</summary>",
            "",
            table(["Organization", "Internship", "Location", "Added"], [role_row(role) for role in group]),
            "</details>",
            "",
        ]
    general_board = "\n".join(sections)

    high_school = sorted(
        (role for role in roles if HIGH_SCHOOL.search(role["title"])),
        key=lambda role: (role["organization"], role["title"]),
    )
    under_18 = "\n".join([
        "# Internships for under-18s",
        "",
        "[General internships](README.md) · **Under 18** · [Suggest a listing](../../issues/new/choose)",
        "",
        f"Updated {today.strftime('%b %-d, %Y')}. Closed programs drop off automatically after their deadline.",
        "",
        "## Verified programs",
        "",
        "Each program publishes an age requirement that includes students under 18. Most have residency or school rules too, so read the eligibility notes and the official page.",
        "",
        table(columns + ["Eligibility notes"], youth),
        "## High school roles on employer job boards",
        "",
        "These postings are aimed at high school students. The employer sets the age rules, so check the posting.",
        "",
        table(["Organization", "Internship", "Location", "Added"], [role_row(role) for role in high_school],
              empty="No high school roles are listed on the tracked employer boards right now."),
    ])
    return general_board, under_18


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Render using the existing employer feed cache.")
    args = parser.parse_args()
    today = (datetime.now(timezone.utc) - timedelta(hours=12)).date()
    cache = read_json(CACHE)
    sources = read_json(ROOT / "data/sources.json")
    programs = list(current_programs(read_json(ROOT / "data/programs.json"), today))
    if not args.offline:
        cache = sync_sources(sources, cache, today)
    general_board, under_18 = render(programs, cache, sources, today)
    if not args.offline:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    readme = ROOT / "README.md"
    before, remainder = readme.read_text(encoding="utf-8").split(START, 1)
    _, after = remainder.split(END, 1)
    readme.write_text(f"{before}{START}\n\n{general_board}\n{END}{after}", encoding="utf-8")
    (ROOT / "UNDER-18.md").write_text(under_18, encoding="utf-8")


if __name__ == "__main__":
    main()
