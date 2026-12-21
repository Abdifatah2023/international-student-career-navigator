"""Shrink the USCIS employer file to the largest employers.

This was run once to create data/employers_fy2023.csv, so you do not need to run it
to use the app. To rebuild it, download the FY 2023 file linked on
https://www.uscis.gov/archive/h-1b-employer-data-hub-files and run:

    python -m scripts.build_employer_extract h1b_datahubexport-2023.csv data/employers_fy2023.csv

The USCIS file has one row per employer, tax ID and address. This adds up the rows
that share an employer name and drops the tax ID and address.
"""

import argparse
import csv
from collections import Counter

# USCIS column -> our column
COUNTS = {
    "Initial Approval": "initial_approvals",
    "Initial Denial": "initial_denials",
    "Continuing Approval": "continuing_approvals",
    "Continuing Denial": "continuing_denials",
}


def build(source: str, target: str, top: int) -> int:
    employers: dict[tuple[str, str], Counter] = {}
    with open(source, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            name = " ".join(row["Employer"].split())
            if name:  # one row in the USCIS file has no employer name
                counts = employers.setdefault((name, row["Fiscal Year"]), Counter())
                counts.update({ours: int(row[theirs]) for theirs, ours in COUNTS.items()})

    # Most decisions first; ties in name order, so the result is always the same.
    largest = sorted(employers.items(), key=lambda e: (-e[1].total(), e[0]))[:top]
    with open(target, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["name", "fiscal_year", *COUNTS.values()])
        for (name, year), counts in sorted(largest, key=lambda e: e[0]):
            writer.writerow([name, year, *(counts[c] for c in COUNTS.values())])
    return len(largest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the employer extract.")
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("--top", type=int, default=500)
    args = parser.parse_args()
    print(f"{build(args.source, args.target, args.top)} employers written")
