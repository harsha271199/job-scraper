"""Import official public data in isolation; exact employer name/state matches only."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, urlopen

from cap_exempt.discovery import import_ipeds, resume_for

IPEDS_URL = "https://nces.ed.gov/ipeds/complete-data-files/HD2025.zip"
USCIS_URL = "https://www.uscis.gov/sites/default/files/document/data/h1b_datahubexport-2023.csv"
DOL_URL = "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/FY26Q4/LCA_Disclosure_Data_FY2026_Q4.xlsx"

def norm(value):
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))

def key(name, state):
    return norm(name), str(state or "").upper().strip()

def header(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())

def download(url, path):
    req = Request(url, headers={"User-Agent": "CareerOps public-data research/1.0"})
    digest = hashlib.sha256()
    with urlopen(req, timeout=120) as response, path.open("wb") as f:
        while chunk := response.read(1024 * 1024):
            f.write(chunk)
            digest.update(chunk)
    return {"url": url, "sha256": digest.hexdigest(), "bytes": path.stat().st_size}

def import_uscis(path, targets):
    counts = defaultdict(int)
    with path.open(encoding="utf-8-sig", errors="strict", newline="") as f:
        reader = csv.DictReader(f)
        names = {header(x): x for x in reader.fieldnames or []}
        required = ["employer", "state", "initialapproval"]
        if not set(required) <= names.keys():
            raise ValueError("Unexpected USCIS CSV schema: " + str(list(names)))
        for row in reader:
            k = key(row[names["employer"]], row[names["state"]])
            if k in targets:
                val = row[names["initialapproval"]].strip().replace(",", "")
                if val.isdigit():
                    counts[k] += int(val)
    return counts

def import_dol(path, targets):
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=True)
    cases, found = {}, set()
    for sheet in workbook.worksheets:
        rows = sheet.values
        columns = {header(v): i for i, v in enumerate(next(rows, ())) if v}
        required = {"casenumber", "casestatus", "visaclass", "employername", "employerstate", "jobtitle"}
        if not required <= columns.keys():
            continue
        found.add(sheet.title)
        def get(row, col):
            i = columns.get(col)
            return row[i] if i is not None and i < len(row) else None
        for row in rows:
            if str(get(row, "visaclass")).upper() != "H-1B" or str(get(row, "casestatus")).upper() != "CERTIFIED":
                continue
            k = key(get(row, "employername"), get(row, "employerstate"))
            if k not in targets:
                continue
            title = str(get(row, "jobtitle") or "")
            role = resume_for(title)
            case = str(get(row, "casenumber") or "")
            if not role or not case:
                continue
            cases[case] = {"case_number": case, "employer": get(row, "employername"),
                           "employer_state": get(row, "employerstate"), "title": title,
                           "resume_recommendation": role, "soc_code": get(row, "soccode"),
                           "worksite_city": get(row, "worksitecity"), "worksite_state": get(row, "worksitestate"),
                           "wage_from": get(row, "wagerateofpayfrom"), "wage_to": get(row, "wagerateofpayto"),
                           "wage_unit": get(row, "wageunitofpay"), "prevailing_wage": get(row, "prevailingwage"),
                           "prevailing_wage_unit": get(row, "pwunitofpay"), "status": "CERTIFIED",
                           "petition_approval_verified": False, "current_opening": False}
    workbook.close()
    if not found:
        raise ValueError("No DOL worksheets with expected schema")
    return list(cases.values())

def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

def run(output, ipeds_url=IPEDS_URL, uscis_url=USCIS_URL, dol_url=DOL_URL, uscis_year=2023, dol_year=2026, dol_file=None):
    output.mkdir(parents=True, exist_ok=True)
    summary = {"sources": {}, "errors": {}, "verified_cap_exempt_employers": 0}
    with tempfile.TemporaryDirectory() as td:
        temp = Path(td)
        candidates = []
        try:
            p = temp / "hd.zip"
            summary["sources"]["ipeds"] = download(ipeds_url, p)
            with zipfile.ZipFile(p) as z:
                name = next(n for n in z.namelist() if Path(n).name.lower() == "hd2025.csv")
                csv_path = temp / "hd2025.csv"
                csv_path.write_bytes(z.read(name))
            candidates = import_ipeds(csv_path)
        except Exception as e:
            summary["errors"]["ipeds"] = str(e)
        dump(output / "ipeds_candidates.json", candidates)
        # Include existing directory leads even if IPEDS is inaccessible.
        seed_path = Path(__file__).resolve().parent / "data" / "visajobs_top100.json"
        leads = json.loads(seed_path.read_text(encoding="utf-8"))
        targets = {key(r["company"], r["state"]) for r in candidates}
        targets |= {key(r["company"], r["reported_state"]) for r in leads}
        targets.discard(("", ""))
        summary["ipeds_candidate_count"] = len(candidates)
        summary["exact_name_state_keys"] = len(targets)
        try:
            p = temp / "uscis.csv"
            summary["sources"]["uscis"] = {**download(uscis_url, p), "fiscal_year": uscis_year}
            counts = import_uscis(p, targets)
            evidence = [{"normalized_name": k[0], "state": k[1], "initial_approvals": n,
                         "fiscal_year": uscis_year, "source_url": uscis_url,
                         "match_status": "name_state_match_needs_entity_review"} for k, n in sorted(counts.items())]
            dump(output / "uscis_initial_approvals.json", evidence)
            summary["uscis_matched_keys"] = len(evidence)
            summary["uscis_positive_initial_approval_keys"] = sum(n > 0 for n in counts.values())
        except Exception as e:
            summary["errors"]["uscis"] = str(e)
        try:
            p = temp / "dol.xlsx"
            if dol_file:
                p = Path(dol_file)
                digest = hashlib.sha256()
                with p.open("rb") as file:
                    while chunk := file.read(1024 * 1024):
                        digest.update(chunk)
                summary["sources"]["dol"] = {"url": dol_url, "sha256": digest.hexdigest(), "bytes": p.stat().st_size, "fiscal_year": dol_year, "input_method": "user_supplied_file_not_independently_authenticated"}
            else:
                summary["sources"]["dol"] = {**download(dol_url, p), "fiscal_year": dol_year}
            cases = import_dol(p, targets)
            for c in cases:
                c.update(source_url=dol_url, fiscal_year=dol_year, match_status="name_state_match_needs_entity_review")
            dump(output / "dol_technical_lcas.json", cases)
            summary["dol_technical_cases"] = len(cases)
            summary["dol_matched_keys"] = len({key(c["employer"], c["employer_state"]) for c in cases})
        except Exception as e:
            summary["errors"]["dol"] = str(e)
    dump(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    return summary

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--ipeds-url", default=IPEDS_URL)
    p.add_argument("--uscis-url", default=USCIS_URL)
    p.add_argument("--uscis-year", type=int, default=2023)
    p.add_argument("--dol-url", default=DOL_URL)
    p.add_argument("--dol-year", type=int, default=2026)
    p.add_argument("--dol-file", type=Path, help="Locally downloaded official DOL workbook, if direct fetch is unavailable")
    a = p.parse_args()
    result = run(a.output, a.ipeds_url, a.uscis_url, a.dol_url, a.uscis_year, a.dol_year, a.dol_file)
    if result["errors"]:
        raise SystemExit(1)
