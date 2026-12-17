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
SITE_DATA = ROOT / "site/data.json"
START = "<!-- internships:start -->"
END = "<!-- internships:end -->"
INTERNSHIP = re.compile(
    r"\bintern(?:s|ships?)?\b|\bco[-‐‑ ]?op\b|\bplacement year\b"
    r"|\b(?:praktikum|pflichtpraktikum|praktikant(?:in|en)?|stagiaires?"
    r"|estágios?|estagiári[oa]s?|becari[oa]s?|prácticas profesionales|tirocinio|tirocinante)\b"
    r"|\bstage\s+(?:de fin d[’']études|conventionné)\b|インターンシップ|实习生|實習生",
    re.IGNORECASE,
)
INTERNSHIP_TYPE = re.compile(r"intern(?:s|ships?)?|co[- ]?op", re.IGNORECASE)
NOT_A_ROLE = re.compile(
    r"\binterested in\b|\b(?:expression of|register your) interest\b"
    r"|\btalent (?:pool|community|network)\b",
    re.IGNORECASE,
)
HIGH_SCHOOL = re.compile(r"\bhigh[- ]school\b", re.IGNORECASE)
REMOTE = re.compile(r"\bremote\b|\banywhere\b", re.IGNORECASE)
NEW_DAYS = 7
PREVIEW = 5
SOFTWARE_DEVELOPMENT = "Software development"
PROGRAM_FORMATS = {
    "internship": ("Internship", "Software development internships"),
    "work-experience": ("Work experience", "Software development work experience"),
    "apprenticeship": ("Apprenticeship", "Software development apprenticeships"),
    "simulation": ("Job simulation", "Free online job simulations"),
}
SIMULATION = "simulation"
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


def smartrecruiters_postings(board):
    offset = 0
    while True:
        url = f"https://api.smartrecruiters.com/v1/companies/{board}/postings"
        result = get_json(f"{url}?destination=PUBLIC&limit=100&offset={offset}")
        page = result["content"]
        total = result["totalFound"]
        if not isinstance(page, list) or not isinstance(total, int) or (not page and offset < total):
            raise ValueError("Invalid SmartRecruiters postings page")
        yield from page
        offset += len(page)
        if offset >= total:
            return


def fetch(source, previous, today):
    board = quote(source["board"], safe="")
    provider = source["provider"]
    if provider == "greenhouse":
        postings = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")["jobs"]
    elif provider == "ashby":
        postings = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]
    elif provider == "lever":
        postings = list(lever_postings(board))
    elif provider == "smartrecruiters":
        postings = list(smartrecruiters_postings(board))
    else:
        raise ValueError(f"Unknown provider {provider!r}")
    if not isinstance(postings, list):
        raise ValueError("Expected a postings list")

    existing = {job["id"]: job["first_seen"] for job in previous.get("jobs", [])}
    jobs = {}
    for posting in postings:
        employment = ""
        if provider == "greenhouse":
            title, url = posting["title"], posting["absolute_url"]
            location = (posting.get("location") or {}).get("name")
            remote = False
        elif provider == "ashby":
            if posting.get("isListed") is False:
                continue
            title, url, location = posting["title"], posting["jobUrl"], posting.get("location")
            remote = posting.get("isRemote") is True or str(posting.get("workplaceType")).lower() == "remote"
            employment = posting.get("employmentType") or ""
        elif provider == "lever":
            title, url = posting["text"], posting["hostedUrl"]
            categories = posting.get("categories") or {}
            location = categories.get("location")
            employment = categories.get("commitment") or ""
            remote = str(posting.get("workplaceType")).lower() == "remote"
        else:
            title = posting["name"]
            posting_id = quote(str(posting["id"]), safe="")
            url = f"https://jobs.smartrecruiters.com/{board}/{posting_id}"
            place = posting.get("location") or {}
            location = place.get("fullLocation") or ", ".join(
                place[key] for key in ("city", "region", "country") if place.get(key)
            )
            remote = place.get("remote") is True
            employment = (posting.get("typeOfEmployment") or {}).get("label") or ""

        title = " ".join(unescape(title).split())
        if NOT_A_ROLE.search(title) or not (
            INTERNSHIP.search(title) or INTERNSHIP_TYPE.fullmatch(employment.strip())
        ):
            continue
        url = official_link(url)
        identifier = str(posting.get("id") or url)
        jobs[identifier] = {
            "id": identifier,
            "organization": source["organization"],
            "title": title,
            "field": source["field"],
            "location": " ".join((location or "See posting").split()),
            "remote": remote or bool(REMOTE.search(f"{title} {location or ''}")),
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
    software_employers = set()  # one listing per employer, counted separately for simulations
    for program in programs:
        expires = program.get("deadline") or program.get("review_by")
        if expires is None:
            raise ValueError(f'{program["title"]} needs a deadline or review_by date')
        official_link(program["url"])
        if today <= date.fromisoformat(expires):
            if program.get("format"):
                if program["format"] not in PROGRAM_FORMATS or not software_program(program):
                    raise ValueError(f'{program["title"]} needs a supported format and under-18 software eligibility')
                employer = (program["organization"].casefold(), program["format"] == SIMULATION)
                if employer in software_employers:
                    raise ValueError(f'{program["organization"]} has multiple under-18 software listings')
                software_employers.add(employer)
                if evidence := program.get("eligibility_url"):
                    official_link(evidence)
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
    left = "today" if days == 0 else "1 day" if days == 1 else f"{days} days"
    when = date.fromisoformat(deadline).strftime("%b %-d, %Y")
    return f"**{when} ({left})**" if days <= 14 else f"{when} ({left})"


def age_range(job):
    age = job.get("minimum_age")
    if age is None:
        return job.get("school_eligibility", "—")
    if job.get("maximum_age") is None:
        return f"{age}+"
    return f'{age}–{job["maximum_age"]}'


def under_18_eligible(program):
    return program.get("minimum_age", 18) < 18 or bool(program.get("school_eligibility"))


def software_program(program):
    return bool(program.get("format")) and program["field"] == SOFTWARE_DEVELOPMENT and under_18_eligible(program)


def simulation(program):
    return program.get("format") == SIMULATION


def teen_software(program):
    """A real under-18 software placement. Job simulations are listed apart from these."""
    return software_program(program) and not simulation(program)


def program_row(job, today, verified):
    row = [cell(job["organization"]), link(job["title"], job["url"]), cell(job["location"])]
    if verified:
        row.append(cell(job["season"]))
    eligibility = age_range(job)
    if job.get("eligibility_url"):
        eligibility = link(eligibility, job["eligibility_url"])
    row += [eligibility, deadline_cell(job, today)]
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
                "remote": False,
                "unavailable": unavailable,
            })
            if any(posting["url"] == job["url"] for posting in role["postings"]):
                continue
            role["postings"].append(job)
            role["remote"] = role["remote"] or job.get("remote", False) or bool(REMOTE.search(job["location"]))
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
    if role["remote"] and not any(REMOTE.search(job["location"]) for job in postings):
        where += " · Remote"
    return [cell(role["organization"]), title, where]


ROLE_COLUMNS = ["Company", "Internship", "Location"]


def role_tables(roles):
    """A short table of the newest roles, one per company, with the rest folded below it."""
    ordered = sorted(roles, key=lambda role: (role["organization"], role["title"]))
    ordered.sort(key=lambda role: role["first_seen"], reverse=True)
    ordered.sort(key=lambda role: not role["new"])
    shown, seen = [], set()
    for role in ordered:
        if len(shown) < PREVIEW and role["organization"] not in seen:
            shown.append(role)
            seen.add(role["organization"])
    rest = sorted((role for role in roles if role not in shown), key=lambda role: (role["organization"], role["title"]))
    lines = [table(ROLE_COLUMNS, [role_row(role) for role in shown])]
    if rest:
        lines += [
            f"<details><summary>{len(rest)} more</summary>",
            "",
            table(ROLE_COLUMNS, [role_row(role) for role in rest]),
            "</details>",
            "",
        ]
    return lines


def render(programs, cache, sources, today):
    fields = {f'{source["provider"]}/{source["board"]}': source["field"] for source in sources}
    youth, general = [], []
    software = {key: [] for key in PROGRAM_FORMATS}
    for job in sorted(programs, key=lambda program: (program.get("deadline", "9999"), program["organization"])):
        verified = under_18_eligible(job)
        rows = software[job["format"]] if software_program(job) else youth if verified else general
        rows.append(program_row(job, today, verified))

    roles = feed_roles(cache, fields, today)
    organizations = {role["organization"] for role in roles}
    organizations |= {program["organization"] for program in programs if not under_18_eligible(program)}
    by_field = {}
    for role in roles:
        by_field.setdefault(role["field"], []).append(role)
    order = [field for field in FIELD_ORDER if field in by_field]
    order += sorted(field for field in by_field if field not in FIELD_ORDER)

    remote = [role for role in roles if role["remote"]]
    new_count = sum(role["new"] for role in roles)
    unavailable = sum(feed.get("unavailable", False) for feed in cache.values())
    summary = (
        f"**{len(roles) + len(general)} open internships** from {len(organizations)} organizations"
        f" · {len(remote)} remote"
    )
    if new_count:
        summary += f" · {new_count} new this week"
    summary += f" · updated {today.strftime('%b %-d, %Y')}"
    if unavailable:
        summary += f" · {unavailable} employer board{'s' if unavailable != 1 else ''} could not be reached"
    jump = " · ".join(
        [f"[Remote]({anchor('Remote')}) ({len(remote)})", f"[Deadlines]({anchor('Deadlines')}) ({len(general)})"]
        + [f"[{field}]({anchor(field)}) ({len(by_field[field])})" for field in order]
    )

    sections = [summary, "", jump, "", "## Remote", ""]
    sections += role_tables(remote) if remote else ["No remote internships right now.", ""]
    sections += ["## Deadlines", "", table(["Organization", "Program", "Location", "Ages", "Deadline"], general)]
    for field in order:
        sections += [f"## {field}", ""] + role_tables(by_field[field])
    general_board = "\n".join(sections)

    high_school = sorted(
        (role for role in roles if HIGH_SCHOOL.search(role["title"])),
        key=lambda role: (role["organization"], role["title"]),
    )
    simulations = software.pop(SIMULATION)
    software_count = sum(map(len, software.values()))
    software_sections = []
    for key, (_, heading) in PROGRAM_FORMATS.items():
        if software.get(key):
            software_sections += [
                f"### {heading}",
                "",
                table(["Company", "Program", "Location", "Intake", "Eligibility", "Applications", "Notes"], software[key]),
            ]
    under_18 = "\n".join([
        "# Internships for under-18s",
        "",
        "[General internships](README.md) · **Under 18** · [Suggest a listing](../../issues/new/choose)",
        "",
        f"Updated {today.strftime('%b %-d, %Y')}. Listings are removed after the application deadline or their scheduled review.",
        "",
        "## Software development",
        "",
        f"**{software_count} companies**, with one placement per company. Check the application column for availability and follow the official link for local language, school and residency requirements.",
        "",
        *software_sections,
        "## Free online job simulations",
        "",
        f"**{len(simulations)} companies.** These are not jobs or placements: they are free, self-paced software tasks set by the company, done online whenever you like, with a certificate at the end. Useful practice and something to put on a CV while you look for a real placement.",
        "",
        table(["Company", "Program", "Location", "Intake", "Eligibility", "Availability", "Notes"], simulations,
              empty="No job simulations are listed right now."),
        "## Other verified programs",
        "",
        "Each program publishes an age requirement that includes students under 18. Most have residency or school rules too, so read the eligibility notes and the official page.",
        "",
        table(["Organization", "Program", "Location", "Season", "Ages", "Deadline", "Eligibility notes"], youth),
        "## High school roles on employer job boards",
        "",
        "These postings are aimed at high school students. The employer sets the age rules, so check the posting.",
        "",
        table(ROLE_COLUMNS, [role_row(role) for role in high_school],
              empty="No high school roles are listed on the tracked employer boards right now."),
    ])
    return general_board, under_18, site_data(programs, roles, organizations, today)


# ---------------------------------------------------------------- website filters
# Every listing gets role types, regions and study levels from its title and locations, so the
# website can filter by them. A listing may sit in more than one of each; none is fine too.

def words(*patterns):
    return re.compile(r"(?<![^\W\d_])(?:" + "|".join(patterns) + r")(?![^\W\d_])", re.IGNORECASE)


ROLE_TYPES = [
    ("software", "Software", words(
        "software", "swe", "sw", "developer", "programmer", "front[- ]?end", "back[- ]?end", "full[- ]?stack",
        "mobile", "ios", "android", "web", "platform", "infrastructure", "devops", "site reliability", "sre",
        "security", r"cyber\w*", "cloud", "autonomy", "simulation", "firmware", "embedded", "computational",
        "information technology", "it", "help desk", "technical support", "applications?", "systems intern", "corporate systems",
    )),
    ("ai", "AI & data", words(
        "machine learning", "ml", "ai", "artificial intelligence", "deep learning", "computer vision", "data",
        "analytics", "foundation models?", "llms?", "nlp", "perception", r"applied scien\w+", "insights",
    )),
    ("hardware", "Hardware & engineering", words(
        "hardware", "electrical", "mechanical", "aerospace", "avionics", "propulsion", "manufacturing",
        r"structur\w+", r"robot\w*", "embedded", "firmware", "fpga", "asic", "silicon", "rf", "gnc", "thermal",
        "civil", "industrial", "materials?", r"chemical engineer\w*", "power electronics", "harness",
        "turbomachinery", "additive", "quality", "test", r"systems? engineer\w*", "integration", "vehicle",
        "battery", "launch", "production", "industrialization", "mechatronics", r"optic\w*", "photonics",
        "process", "reliability", "supplier", "facilities", "construction", "adas", "fluid", "wireless",
        "safety", "mission",
    )),
    ("science", "Science & research", words(
        r"research\w*", r"scien\w+", "lab", r"biolog\w*", r"chemist\w*", r"neuro\w*", "clinical", "physics",
        r"econom\w+", "histopathology", r"bio\w*", r"medic\w*", r"health\w*", r"environment\w*",
    )),
    ("product", "Product & design", words(
        "product", r"design\w*", "ux", "ui", "user experience", "creative", "artist", "art", r"animat\w+",
        "3d", "brand", r"photograph\w*", "producer", "arts?", "museums?",
    )),
    ("finance", "Finance & quant", words(
        r"quant\w*", "trad(?:er|ing)", "finance", "financial", "fp&a", "tax", r"audit\w*", "treasury",
        r"invest\w*", "banking", "accounting", "accountant", "capital markets", "mergers", "acquisitions",
        "m&a", "risk", r"actuar\w*", "corporate access", "economist",
    )),
    ("business", "Business & operations", words(
        "business", "marketing", "sales", "sdr", "operations?", r"strateg\w*", "communications?", "people",
        "hr", "human resources", r"recruit\w*", "talent", "legal", "policy", "supply chain", "procurement",
        "partnerships?", "growth", "content", "social media", "customer", r"account manag\w+", "go-to-market",
        "gtm", r"consult\w*", "mba", "sourcing", "logistics", "planning", r"program manag\w+",
        r"project manag\w+", "pmo", "enablement", "culture", "events?", "community", "editorial",
        r"journalis\w+", "writer", "compliance", "affairs", "relations", "rewards", "translation",
        "implementations?", "deployment", "improvement",
    )),
]
ENGINEERING = words(r"engineer\w*")
ROLE_OTHER = ("other", "Other roles")

US_STATES = re.compile(
    r"(?:^|[,\s])(?:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NJ|NM"
    r"|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b(?!-)"
)
REGIONS = [
    ("us", "United States", words(
        "united states", "usa", r"u\.s\.a?\.?", "us", "new york", "nyc", "san francisco", "sf", "bay area",
        "seattle", "bellevue", "boston", "austin", "chicago", "los angeles", "mountain view", "palo alto",
        "menlo park", "redmond", "sunnyvale", "san jose", "san mateo", "foster city", "somerville", "denver",
        "atlanta", "miami", "dallas", "houston", "washington", "pittsburgh", "philadelphia", "detroit",
        "southfield", "long beach", "hawthorne", "starbase", "mcgregor", "cape canaveral", "vandenberg",
        "california", "texas", "florida", "michigan", "massachusetts", "colorado", "virginia", "illinois",
        "ohio", "georgia", "arizona", "utah", "oregon", "north carolina", "new jersey", "maryland",
        "minnesota", "pennsylvania", "spacex site", "irvine", "san diego", "fremont", "reno", "cary",
        "raleigh", "durham", "nashville", "salt lake", "phoenix", "portland", r"st\.? louis", "kansas city",
        "columbus", "indianapolis", "ann arbor", "princeton", "stamford", "greenwich", "hoboken",
        "jersey city", "brooklyn", "middle river", "huntsville", "el segundo", "torrance", "santa clara",
        "redwood city", "burlingame", "emeryville", "oakland", "berkeley", "culver city", "santa monica",
        "pasadena", "plano", "charlotte", "tampa", "orlando",
    )),
    ("canada", "Canada", words(
        "canada", "can", "toronto", "vancouver", "montr[eé]al", "waterloo", "ottawa", "calgary", "kitchener",
        "ontario", "quebec", "british columbia",
    )),
    ("europe", "Europe & UK", words(
        "united kingdom", "uk", "england", "london", "cambridge(?!,? ?ma)", "oxford", "manchester",
        "edinburgh", "bristol", "ireland", "dublin", "france", "paris", "toulouse", "lyon", "germany", "berlin",
        "munich", "m[üu]nchen", "hamburg", "frankfurt", "stuttgart", "netherlands", "amsterdam", "rotterdam",
        "eindhoven", "delft", "belgium", "brussels", "ghent", "leuven", "antwerp", "spain", "madrid",
        "barcelona", "portugal", "lisbon", "porto", "italy", "milan", "rome", "turin", "switzerland",
        "z[üu]rich", "geneva", "lausanne", "austria", "vienna", "poland", "warsaw", "pl", "krak[oó]w",
        "wroc[lł]aw", r"czech\w*", "prague", "hungary", "budapest", "romania", "bucharest", "serbia",
        "belgrade", "greece", "athens", "sweden", "stockholm", "norway", "oslo", "denmark", "copenhagen",
        "finland", "fi", "helsinki", "tampere", "iceland", "reykjav[ií]k", "estonia", "tallinn", "lithuania",
        "vilnius", "latvia", "riga", "ukraine", "kyiv", "bulgaria", "sofia", "croatia", "zagreb",
        "luxembourg", "europe", "emea", "eu", "cyprus", "malta", "slovakia", "slovenia",
    )),
    ("asia", "Asia & Pacific", words(
        "singapore", "china", "shanghai", "beijing", "shenzhen", "hangzhou", "hong kong", "taiwan", "taipei",
        "japan", "tokyo", "osaka", "korea", "seoul", "india", "bangalore", "bengaluru", "hyderabad",
        "mumbai", "pune", "delhi", "gurgaon", "gurugram", "noida", "chennai", "australia", "sydney",
        "melbourne", "brisbane", "new zealand", "auckland", "philippines", "manila", "vietnam", "hanoi",
        "thailand", "bangkok", "malaysia", "kuala lumpur", "indonesia", "jakarta", "apac", "asia",
    )),
    ("latam", "Latin America", words(
        "mexico", "m[eé]xico", "cdmx", "guadalajara", "monterrey", "colombia", "bogot[aá]", "medell[ií]n",
        "brazil", "brasil", "s[aã]o paulo", "rio de janeiro", "per[uú]", "lima", "argentina", "buenos aires",
        "chile", "santiago", "uruguay", "montevideo", "costa rica", "latam", "latin america", "ecuador",
    )),
    ("mea", "Middle East & Africa", words(
        "israel", "tel aviv", "haifa", "uae", "dubai", "abu dhabi", "saudi", "riyadh", "qatar", "doha",
        "egypt", "cairo", "south africa", "cape town", "johannesburg", "nigeria", "lagos", "kenya", "nairobi",
        "morocco", "ghana", "turkey", "istanbul", "africa", "middle east",
    )),
]

LEVELS = [
    ("school", "High school"),
    ("undergrad", "Undergraduate"),
    ("masters", "Master's & MBA"),
    ("phd", "PhD"),
]
PHD = words(r"ph\.?d\.?", "doctoral")
MASTERS = words("masters?", "master's", "ms", "msc", r"m\.s\.", "mba", "m1", "m2", "graduate")
UNDERGRAD = words("bs", "ba", "bsc", r"b\.s\.", "bachelor'?s?", r"undergrad\w*")


def role_types(title):
    found = [key for key, _, pattern in ROLE_TYPES if pattern.search(title)]
    if not found and ENGINEERING.search(title):
        found = ["hardware"]
    if not found and PHD.search(title):
        found = ["science"]
    return found or [ROLE_OTHER[0]]


def regions(places):
    found = []
    for place in places:
        canada = REGIONS[1][2].search(place)
        for key, _, pattern in REGIONS:
            if key == "us" and not canada and US_STATES.search(place.replace("Amsterdam, NH", "")):
                found.append(key)
            elif pattern.search(place):
                found.append(key)
    return [key for key, _, _ in REGIONS if key in found]


def levels(title, under_18=False):
    if under_18 or HIGH_SCHOOL.search(title):
        return ["school"]
    found = []
    if UNDERGRAD.search(title) or not (PHD.search(title) or MASTERS.search(title)):
        found.append("undergrad")
    if MASTERS.search(title):
        found.append("masters")
    if PHD.search(title):
        found.append("phd")
    return found


def facets():
    return {
        "types": [[key, label] for key, label, _ in ROLE_TYPES] + [list(ROLE_OTHER)],
        "regions": [[key, label] for key, label, _ in REGIONS],
        "levels": [list(level) for level in LEVELS],
    }


def site_data(programs, roles, organizations, today):
    """Everything the website needs, as plain data. The page builds its own markup from it."""
    ordered = sorted(roles, key=lambda role: (role["organization"].casefold(), role["title"].casefold()))
    return {
        "updated": today.isoformat(),
        "organizations": len(organizations),
        "fields": [field for field in FIELD_ORDER if any(role["field"] == field for role in roles)]
        + sorted({role["field"] for role in roles} - set(FIELD_ORDER)),
        "facets": facets(),
        "roles": [
            {
                "org": role["organization"],
                "title": role["title"],
                "field": role["field"],
                "locations": [
                    {"name": job["location"], "url": job["url"]}
                    for job in sorted(role["postings"], key=lambda job: job["location"])
                ],
                "remote": role["remote"],
                "new": role["new"],
                "added": role["first_seen"],
                "highSchool": bool(HIGH_SCHOOL.search(role["title"])),
                "recheck": role["unavailable"],
                "types": role_types(role["title"]),
                "regions": regions([job["location"] for job in role["postings"]]) or regions([role["title"]]),
                "levels": levels(role["title"]),
            }
            for role in ordered
        ],
        "programs": [
            {
                "org": program["organization"],
                "title": program["title"],
                "url": official_link(program["url"]),
                "field": program["field"],
                "location": program["location"],
                "remote": program.get("remote", False),
                "season": program["season"],
                "ages": age_range(program),
                "deadline": program.get("deadline"),
                "note": program.get("application_note"),
                "reviewBy": program.get("review_by"),
                "details": program.get("details"),
                "eligibility": program.get("school_eligibility"),
                "eligibilityUrl": program.get("eligibility_url"),
                "format": PROGRAM_FORMATS[program["format"]][0] if program.get("format") else None,
                "under18": under_18_eligible(program),
                "teenSoftware": teen_software(program),
                "simulation": simulation(program),
                "types": role_types(program["field"]),
                "regions": regions([program["location"]]),
                "levels": levels(program["title"], under_18_eligible(program)),
            }
            for program in sorted(programs, key=lambda program: (program.get("deadline") or "9999", program["organization"]))
        ],
    }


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
    general_board, under_18, site = render(programs, cache, sources, today)
    SITE_DATA.parent.mkdir(exist_ok=True)
    SITE_DATA.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if not args.offline:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    readme = ROOT / "README.md"
    before, remainder = readme.read_text(encoding="utf-8").split(START, 1)
    _, after = remainder.split(END, 1)
    readme.write_text(f"{before}{START}\n\n{general_board}\n{END}{after}", encoding="utf-8")
    (ROOT / "UNDER-18.md").write_text(under_18, encoding="utf-8")


if __name__ == "__main__":
    main()
