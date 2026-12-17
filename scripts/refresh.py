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

        if not INTERNSHIP.search(title):
            continue
        url = official_link(url)
        identifier = str(posting.get("id") or url)
        jobs[identifier] = {
            "id": identifier,
            "organization": source["organization"],
            "title": unescape(title),
            "field": source["field"],
            "location": location or "See posting",
            "url": url,
            "first_seen": existing.get(identifier, today.isoformat()),
        }
    return {"jobs": sorted(jobs.values(), key=lambda job: job["id"])}


def sync_sources(sources, cache, today):
    def sync(source):
        key = f'{source["provider"]}/{source["board"]}'
        previous = cache.get(key, {})
        try:
            return key, fetch(source, previous, today)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"{key}: {error}")
            return key, {"jobs": previous.get("jobs", []), "unavailable": True}

    with ThreadPoolExecutor(max_workers=6) as pool:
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


def table(columns, rows):
    if not rows:
        return "No current listings in this section.\n"
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def program_row(job, verified):
    age = job.get("minimum_age")
    if age is None:
        age_range = "Age not specified"
    elif job.get("maximum_age") is None:
        age_range = f"{age}+"
    else:
        age_range = f'{age}–{job["maximum_age"]}'
    row = [
        cell(job["organization"]),
        f'[{cell(job["title"])}]({official_link(job["url"])})',
        cell(job["field"]),
        cell(job["location"]),
        cell(job["season"]),
        age_range,
        cell(job.get("deadline") or job["application_note"]),
    ]
    if verified:
        row.append(cell(job["details"]))
    return row


def render(programs, cache):
    youth, general = [], []
    for job in sorted(programs, key=lambda program: (program.get("deadline", "9999"), program["organization"])):
        verified = job.get("minimum_age", 18) < 18
        (youth if verified else general).append(program_row(job, verified))

    seen = set()
    live = []
    for feed in cache.values():
        for job in feed["jobs"]:
            if job["url"] not in seen:
                seen.add(job["url"])
                live.append((job, feed.get("unavailable", False)))
    live.sort(key=lambda listing: (-date.fromisoformat(listing[0]["first_seen"]).toordinal(),
                                   listing[0]["organization"], listing[0]["title"]))
    columns = ["Organization", "Internship", "Field", "Location"]
    program_columns = columns + ["Season", "Ages", "Deadline or status"]
    live_rows = [
        [
            cell(job["organization"]),
            f'[{cell(job["title"])}]({official_link(job["url"])})',
            cell(job["field"]),
            cell(job["location"]),
            cell(job["first_seen"]),
            "Recheck posting" if unavailable else "Listed",
        ]
        for job, unavailable in live
    ]
    unavailable_count = sum(feed.get("unavailable", False) for feed in cache.values())
    status = (
        f"{len(cache) - unavailable_count} of {len(cache)} enrolled feeds available on the latest refresh."
        if cache else "The first employer feed refresh is pending."
    )
    under_18 = "\n".join([
        "# Verified under-18 internships",
        "",
        "[General internships](README.md) · **Under 18**",
        "",
        "These programs publish age requirements that include students under 18. Check the linked posting for all eligibility rules.",
        "",
        table(program_columns + ["Eligibility notes"], youth),
        "[Suggest a listing or a correction](../../issues/new/choose)",
        "",
    ])
    general_board = "\n".join([
        "## General internships",
        "",
        table(program_columns, general),
        "## Employer feed listings",
        "",
        "Newest discoveries appear first. See the employer posting for eligibility and closing dates.",
        "",
        status,
        "",
        table(columns + ["First seen", "Status"], live_rows),
    ])
    return general_board, under_18


def replace_board(template, board):
    before, remainder = template.split(START, 1)
    _, after = remainder.split(END, 1)
    return f"{before}{START}\n\n{board}\n{END}{after}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Render using the existing employer feed cache.")
    args = parser.parse_args()
    today = (datetime.now(timezone.utc) - timedelta(hours=12)).date()
    readme = ROOT / "README.md"
    template = readme.read_text(encoding="utf-8")
    cache = read_json(CACHE)
    programs = list(current_programs(read_json(ROOT / "data/programs.json"), today))
    if not args.offline:
        cache = sync_sources(read_json(ROOT / "data/sources.json"), cache, today)
    general_board, under_18 = render(programs, cache)
    page = replace_board(template, general_board)
    if not args.offline:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    readme.write_text(page, encoding="utf-8")
    (ROOT / "UNDER-18.md").write_text(under_18, encoding="utf-8")


if __name__ == "__main__":
    main()
