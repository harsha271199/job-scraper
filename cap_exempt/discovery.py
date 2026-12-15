"""Evidence-first cap-exempt discovery helpers for Career Ops.

No applications, messages or changes to the regular scraper's persistent state.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / "employers.json"
ROLE_GROUPS = {
    "AWS & Multi-Cloud DevOps Engineer": r"aws.*devops|devops.*aws",
    "AWS & Multi-Cloud Engineer": r"aws.*(?:engineer|administrator)|multi.cloud.*engineer",
    "Platform SRE Engineer": r"site reliability|\bsre\b|research platform|platform (?:engineer|operations)|research infrastructure",
    "DevOps Engineer": r"devops|hpc|research computing|linux systems|scientific computing",
    "Cloud Engineer": r"cloud (?:engineer|architect|administrator|systems|services|infrastructure)|azure.*engineer",
    "Infrastructure Automation": r"automation engineer|systems programmer|integration specialist",
    "Network Engineer": r"network (?:engineer|analyst|administrator|specialist)",
    "Infrastructure Engineer": r"systems (?:engineer|administrator|analyst)|infrastructure (?:engineer|specialist)|it (?:engineer|systems administrator)",
    "Data Engineering": r"data engineer|analytics engineer|etl (?:developer|engineer)|data warehouse|data infrastructure",
    "Data Analytics": r"data analyst|institutional research analyst|bi (?:developer|analyst)|business intelligence|reporting analyst|research analyst",
    "Software Engineer & AI": r"ai engineer|machine learning engineer|research informatics developer",
    "Software Engineering": r"software (?:engineer|developer)|programmer analyst|application developer|scientific software",
}
EXCLUDED_TITLE = re.compile(r"\b(?:intern|internship|postdoc|professor|director|principal|staff scientist|vice president|manager|chief)\b", re.I)
RESTRICTIONS = {
    "no_sponsorship": r"\b(?:no (?:visa |employment )?sponsorship(?: is)? (?:available|provided|offered)|(?:will not|cannot|unable to|does not) (?:provide |offer |support )?(?:visa |employment )?sponsor(?:ship)?|not eligible for (?:visa |employment )?sponsorship|without (?:current or future |future |employer |visa )?sponsorship)\b",
    "citizenship_or_pr": r"\b(?:must be (?:a )?(?:u\.?s\.? citizen|united states citizen|(?:lawful )?permanent resident)|(?:u\.?s\.? citizenship|united states citizenship|permanent residency) (?:is )?required)\b",
    "clearance": r"\b(?:must (?:have|obtain|maintain) (?:an? )?(?:active )?(?:(?:secret|top secret|ts/sci) )?(?:security )?clearance|(?:active |secret |top secret |ts/sci )?(?:security )?clearance (?:is )?required)\b",
}
POSITIVE = re.compile(r"\b(?:visa sponsorship is available|h-1b sponsorship is available|will sponsor (?:an? )?(?:h-1b|employment visa)|(?:visa|h-1b) sponsorship (?:is )?offered)\b", re.I)

def resume_for(title):
    if EXCLUDED_TITLE.search(title or ""):
        return None
    return next((role for role, pattern in ROLE_GROUPS.items() if re.search(pattern, title or "", re.I)), None)

def classify_job(description, employer):
    """Conservative first-pass triage. Never equate no match with eligibility."""
    text = " ".join((description or "").split())
    hits = []
    for reason, pattern in RESTRICTIONS.items():
        match = re.search(pattern, text, re.I)
        if match:
            hits.append({"reason": reason, "text": match.group()})
    # A positive phrase cannot override a restriction; flag conflict for review.
    positive = POSITIVE.search(text)
    if hits:
        return {"status": "excluded_or_conflict_review", "evidence": hits,
                "explicit_positive": positive.group() if positive else None}
    if positive:
        return {"status": "explicit_sponsorship_language_review", "evidence": [positive.group()]}
    if not text:
        return {"status": "description_missing", "evidence": []}
    return {"status": "department_confirmation_required", "evidence": []}

def canonical_url(url):
    parts = urlsplit(url)
    # Keep query strings: some ATSs store their actual requisition IDs there.
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))

def load_registry(path=REGISTRY):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    required = {"company", "organization_type", "cap_exempt_status", "staff_sponsorship_status", "official_url"}
    seen = set()
    for row in rows:
        if not required <= row.keys():
            raise ValueError("Missing required employer fields")
        key = row["company"].strip().casefold()
        if not key or key in seen:
            raise ValueError("Duplicate or empty employer name: " + key)
        seen.add(key)
    return rows

def import_ipeds(source):
    """Read NCES HD CSV (unzip first). Candidate discovery, not cap verification."""
    raw = Path(source).read_bytes()
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw.decode("cp1252", errors="replace")
    import io
    with io.StringIO(decoded, newline="") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [x.strip().strip("\ufeff").upper() for x in reader.fieldnames or []]
        required = {"UNITID", "INSTNM", "CITY", "STABBR", "CONTROL", "ICLEVEL"}
        if not required <= set(reader.fieldnames or []):
            raise ValueError("Expected IPEDS HD directory columns; missing: " + str(sorted(required - set(reader.fieldnames or []))))
        output = {}
        for row in reader:
            if str(row["CONTROL"]).strip() not in {"1", "2"} or str(row["ICLEVEL"]).strip() != "1":
                continue
            if row.get("CYACTIVE", "1").strip() != "1" or row.get("DEGGRANT", "1").strip() != "1":
                continue
            if row["STABBR"] not in set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()):
                continue
            output[row["UNITID"]] = {
                "source_id": "IPEDS:" + row["UNITID"], "company": row["INSTNM"],
                "city": row["CITY"], "state": row["STABBR"],
                "organization_type": "public_university" if row["CONTROL"] == "1" else "private_nonprofit_university",
                "source_url": "https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx?goToReportId=7",
                "institution_website": row.get("WEBADDR", ""),
                "cap_exempt_status": "candidate_unverified",
                "staff_sponsorship_status": "unknown", "official_url": "", "careers_url": "", "platform": "unverified",
                "initial_h1b_history": None, "technical_lca_history": None,
                "everify": None, "opt_policy": None, "stem_opt_policy": None, "i983_policy": None,
                "state_restrictions": None, "legal_entity_verified": False,
            }
    return list(output.values())

def fetch_description(job, js):
    """Fetch public Workday job detail or explicit JSON-LD JobPosting description."""
    from bs4 import BeautifulSoup
    url = job["link"]
    match = re.match(r"https://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[\w-]+/)?([\w-]+)(/job/[^?#]+)", url)
    try:
        if match:
            tenant, host, site, jobpath = match.groups()
            api = f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{jobpath}"
            info = js._request(api).json().get("jobPostingInfo", {})
            html = info.get("jobDescription", "")
            return BeautifulSoup(html, "html.parser").get_text(" ", strip=True), info.get("endDate")
        page = BeautifulSoup(js._request(url).text, "html.parser")
        for script in page.find_all("script", type="application/ld+json"):
            try:
                payload = json.loads(script.get_text())
            except (ValueError, TypeError):
                continue
            for obj in js._walk_json(payload):
                if isinstance(obj, dict) and obj.get("@type") == "JobPosting":
                    desc = obj.get("description", "")
                    return BeautifulSoup(desc, "html.parser").get_text(" ", strip=True), obj.get("validThrough")
    except Exception as exc:
        js.log_error(job["company"], f"Job detail: {exc}")
    return "", None

def discover(registry):
    """Reuse existing ATS adapters in an isolated CLI process. No writes to shared seen links."""
    import job_scraper as js
    js.results.clear()
    js.old_links.clear()
    js.error_messages.clear()
    js.keyword_match = lambda title: resume_for(title) is not None
    by_name = {e["company"]: e for e in registry}
    attempted, deferred = [], []
    for row in registry:
        if not row.get("careers_url") or row.get("platform") not in {"workday", "official", "greenhouse", "lever", "ashby"}:
            deferred.append(row["company"])
            continue
        attempted.append(row["company"])
        try:
            js.scrape_company(row)
        except Exception as exc:
            js.log_error(row["company"], str(exc))
    jobs, seen = [], set()
    for job in js.results:
        key = canonical_url(job["link"])
        if key in seen:
            continue
        seen.add(key)
        employer = by_name[job["company"]]
        description, closing = fetch_description(job, js)
        jobs.append({**job, "track": "cap_exempt_candidate", "resume_recommendation": resume_for(job["title"]),
                     "cap_exempt_status": employer["cap_exempt_status"],
                     "staff_sponsorship_status": employer["staff_sponsorship_status"],
                     "policy_url": employer.get("policy_url"),
                     "job_sponsorship": classify_job(description, employer),
                     "description": description, "closing_date": closing,
                     "review_required": True})
    return {"attempted": attempted, "deferred": deferred, "errors": js.error_messages[:],
            "jobs": jobs, "note": "Public listing and available JD evidence; expiration, experience, wages and sponsorship still require review."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=str(REGISTRY))
    parser.add_argument("--ipeds-csv", help="Import candidate institutions from an NCES HD CSV")
    parser.add_argument("--discover", action="store_true", help="Run shared scraper adapters; no notifications or submissions")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.ipeds_csv and args.discover:
        parser.error("Choose one mode")
    if args.ipeds_csv:
        result = {"candidates": import_ipeds(args.ipeds_csv)}
    elif args.discover:
        result = discover(load_registry(args.registry))
    else:
        result = {"employers": load_registry(args.registry)}
    Path(args.output).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
