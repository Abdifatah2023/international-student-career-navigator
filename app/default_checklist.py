"""Starting checklist for a new account, as (title, source_url).

All but Form I-983 are shortened from the USCIS "Checklist of Required Initial Evidence" for Form I-765
(read 2026-12-20). USCIS says that list does not replace the form instructions.
"""

EVIDENCE_URL = (
    "https://www.uscis.gov/forms/filing-guidance/"
    "checklist-of-required-initial-evidence-for-form-i-765-for-informational-purposes-only"
)
FORM_URL = "https://www.uscis.gov/i-765"
I983_URL = "https://studyinthestates.dhs.gov/form-i-983-overview"

DEFAULT_CHECKLIST = [
    ("Form I-765 and filing fee", FORM_URL),
    ("Copy of Form I-94, passport or other travel document", EVIDENCE_URL),
    ("Two identical passport-style photos", EVIDENCE_URL),
    ("Copy of last work permit (EAD), or a government ID if you never had one", EVIDENCE_URL),
    ("OPT: Form I-20 signed by the DSO within 30 days before filing", EVIDENCE_URL),
    ("OPT: past SEVIS numbers and any earlier CPT or OPT, for Part 6 of the form", EVIDENCE_URL),
    ("STEM OPT: Form I-983 training plan, signed and given to the DSO", I983_URL),
    ("STEM OPT: Form I-20 signed by the DSO within 60 days before filing", EVIDENCE_URL),
    ("STEM OPT: evidence of the qualifying STEM degree", EVIDENCE_URL),
    (
        "STEM OPT based on an earlier degree: evidence the school is accredited"
        " and SEVP-certified",
        EVIDENCE_URL,
    ),
]
