import tempfile
import unittest
from pathlib import Path

from cap_exempt.discovery import (
    canonical_url, classify_job, import_ipeds, load_registry, resume_for,
)

class CapExemptTests(unittest.TestCase):
    def test_role_matching(self):
        self.assertEqual(resume_for("HPC Systems Engineer II"), "DevOps Engineer")
        self.assertEqual(resume_for("Research Data Engineer"), "Data Engineering")
        self.assertEqual(resume_for("Institutional Research Analyst"), "Data Analytics")
        self.assertEqual(resume_for("AWS DevOps Engineer"), "AWS & Multi-Cloud DevOps Engineer")
        self.assertEqual(resume_for("Programmer Analyst II"), "Software Engineering")
        self.assertIsNone(resume_for("Professor of Computer Science"))
        self.assertIsNone(resume_for("Data Engineer Intern"))

    def test_sponsorship_not_inferred(self):
        e = {"cap_exempt_status": "employer_confirmed"}
        self.assertEqual(classify_job("", e)["status"], "description_missing")
        self.assertEqual(classify_job("Bachelor's degree required.", e)["status"], "department_confirmation_required")
        self.assertEqual(classify_job("Visa sponsorship is available.", e)["status"], "explicit_sponsorship_language_review")
        self.assertEqual(classify_job("We cannot sponsor visas.", e)["status"], "excluded_or_conflict_review")
        self.assertEqual(classify_job("US citizenship required. Visa sponsorship is available.", e)["status"], "excluded_or_conflict_review")
        self.assertEqual(classify_job("Must obtain a security clearance.", e)["status"], "excluded_or_conflict_review")

    def test_url(self):
        self.assertEqual(canonical_url("https://EXAMPLE.org/job/?id=9#top"), "https://example.org/job?id=9")
        self.assertNotEqual(canonical_url("https://example.org/job?id=1"), canonical_url("https://example.org/job?id=2"))

    def test_ipeds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hd.csv"
            path.write_text("UNITID,INSTNM,CITY,STABBR,CONTROL,ICLEVEL,WEBADDR\n1,Public University,City,AZ,1,1,example.edu\n2,Private For Profit,City,AZ,3,1,example.com\n3,Community College,City,AZ,1,2,example.edu\n4,Private Nonprofit,City,TX,2,1,example.edu\n", encoding="utf-8")
            rows = import_ipeds(path)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(row["cap_exempt_status"] == "candidate_unverified" for row in rows))

    def test_registry(self):
        rows = load_registry()
        self.assertGreaterEqual(len(rows), 6)
        self.assertTrue(all(row.get("policy_url") for row in rows))

if __name__ == "__main__":
    unittest.main()
