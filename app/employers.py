"""Employer lookup: H-1B decisions by employer, from a USCIS file."""

import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app import db
from app.auth import CurrentUser

SOURCE_URL = "https://www.uscis.gov/archive/h-1b-employer-data-hub-files"
# The file adds up to about 177,000 approvals. USCIS reported 386,318 for the full year.
DATA_NOTE = (
    "Shows the 500 employers with the most H-1B decisions in the USCIS file for fiscal"
    " year 2023. That file holds less than half of the year's approvals, so real totals"
    " are higher. An employer missing here may still sponsor, and past sponsorship does"
    " not promise future sponsorship."
)
MAX_RESULTS = 20

router = APIRouter(prefix="/api/employers", tags=["employers"])


class Employer(BaseModel):
    name: str
    fiscal_year: int
    initial_approvals: int
    initial_denials: int
    continuing_approvals: int
    continuing_denials: int


class SearchResult(BaseModel):
    employers: list[Employer]
    more: bool  # true if some matches were left out
    note: str = DATA_NOTE
    source_url: str = SOURCE_URL


@router.get("", summary="Search employers by name")
def search(q: Annotated[str, Query(max_length=100)], user: CurrentUser) -> SearchResult:
    # Must match how search_name is built in db/schema.sql.
    search_name = re.sub(r"[^a-z0-9]", "", q.lower())
    if len(search_name) < 2:
        raise HTTPException(status_code=422, detail="Enter at least 2 letters or digits.")
    rows = db.search_employers(search_name, MAX_RESULTS + 1)
    return SearchResult(
        employers=[Employer(**row) for row in rows[:MAX_RESULTS]],
        more=len(rows) > MAX_RESULTS,
    )
