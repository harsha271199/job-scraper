# Cap-exempt discovery track (Career Ops)

Goal: 500 **verified legal employers**, with priority on relevant staff jobs and actual interview outcomes. Target allocation across qualified applications: 60% regular sponsorship / 40% cap-exempt. Never apply merely to fill a quota.

## Phase 1
- Six seed institutions have official employer-policy sources. These are not six verified current job sponsorship offers. ASU explicitly describes cap exemption; other universities have category-level evidence and conditional staff policies. Legal petitioner identity and initial petition history remain to be verified.
- Import NCES IPEDS HD directory CSV to discover public and private nonprofit four-year institutions. Candidates are **unverified**, not counted toward the 500 verified-employer goal. Community colleges, hospitals, research organizations and labs need additional importers. Campus records are not automatically distinct legal employers.
- Reuse existing public ATS scrapers in a separate process. The experimental discovery command does not write seen_links.csv, send Telegram, submit applications or consume Tsenta credits. Workday inherits existing 100-listing limit; official HTML coverage may be incomplete. No newly supported ATS is claimed. All job rows are review-required.
- Title-based recommendations use the current twelve resume profiles. Actual JD-to-resume matching, eligibility and wage ranking are separate pending tasks.
- Public job descriptions are retrieved from Workday detail or structured JobPosting markup when available. Missing JD is not evidence of eligibility. Phrase rules are first-pass flags, not legal determinations.

## Run from repository root
```bash
python -m unittest test_cap_exempt
python -m cap_exempt.discovery --output /tmp/cap_exempt_registry.json
python -m cap_exempt.discovery --ipeds-csv /path/to/hd2025.csv --output /tmp/cap_candidates.json
python -m cap_exempt.discovery --discover --output /tmp/cap_jobs.json
```

## Evidence sources
- USCIS H-1B specialty occupations: https://www.uscis.gov/working-united-states/temporary-workers/h-1b-specialty-occupations-dod-cooperative-research-and-development-project-workers-and-fashion-models
- NCES IPEDS HD files: https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx?goToReportId=7
- DOL LCA disclosure: https://www.dol.gov/agencies/eta/foreign-labor/performance
- USCIS H-1B Employer Data Hub: https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub
- NSF FFRDC list: https://ncses.nsf.gov/resource/master-gov-lists-ffrdc
- IRS tax-exempt lookup: https://www.irs.gov/charities-non-profits/search-for-tax-exempt-organizations
- Discovery leads: Ellis, MyVisaJobs, VisaJobs, H1B Atlas, HigherEdJobs, HERC, EDUCAUSE, ASU Interstride and employer portals. Respect access terms; no authenticated scraping without permission.

## Next acceptance gates
1. Import candidate pools, deduplicate by legal entity and aliases, independently verify exemption evidence and policy. Match USCIS initial approvals and DOL technical LCAs without equating LCAs to approved petitions. Identify job titles, salary/year/location, employer legal name and source dates.
2. Verify E-Verify, OPT, STEM OPT, I-983 and state/department restrictions separately; keep unknown as null. Government or national lab affiliation alone is not proof of exemption. Store public hiring department contacts only.
3. Add and fixture-test PageUp, PeopleAdmin, iCIMS and Oracle adapters, plus campus-specific variants. Validate pagination, closed listings and canonical requisition deduplication against existing tracking.
4. Implement full JD matching to verified resume evidence and appropriate experience ranges; exclude explicit incompatible requirements. Compare wages using occupation/geography/level and actual wage obligations, not a single universal salary floor.
5. Integrate with shared registry, existing alerts and tracker after tests and live validation. Track qualified recruiter screens/interviews by discovery lane and resume mode. Do not auto-apply or change production scheduler as part of this branch.

Public records must not contain personal resumes, credentials, private recruiter data or immigration identifiers.

## Data collection update — 2026-12-14

- `data/visajobs_top100.json`: 100 reported employer records from VisaJobs, updated 2026-11-18. Reported FY2024–26 certified LCA totals and USCIS approvals are aggregate history, not verified initial approvals or technical cases.
- `data/nsf_ffrdc_2026.json`: 41 FFRDCs and 30 distinct administrator names from the official NSF February 2026 list. Administrator name is not a verified legal petitioner. Overlap with the university and sponsorship directories must be reconciled.
- `data/technical_lca_examples.json`: one official employer notice and three reported certified technical/administrative LCA examples; not vacancies.
- `bulk_import.py`: reproducible ingestion of the NCES 2025 HD directory, USCIS FY2023 public CSV and DOL FY2025 Q4 disclosure XLSX. Uses name/state matches, retains evidence provenance and never marks candidate matches legally verified. Default USCIS file is historical, not the latest fiscal year. Provide a newer verified CSV and fiscal year via arguments when available. Title-based DOL matching is intentionally conservative and incomplete; exact legal entity linkage and alternate title mapping remain separate tasks.
- `.github/workflows/cap-exempt-data.yml`: isolated import job with downloadable artifact and explicit failure reporting. No changes to the regular hourly scraper, Telegram or application execution.

Run locally (network access required):
```bash
python -m pip install openpyxl
python -m cap_exempt.bulk_import --output cap_exempt_output
```
Read summary.json for actual counts and source errors. A failed source must not be counted as zero filings. The registry is not ready for production and the target of 500 independently verified legal employers remains outstanding.
