"""Web layer: validates requests, calls the logic, stores and returns results."""

import logging
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app import db
from app.opt_rules import SOURCE_URL, NoFilingWindowError, opt_filing_window

load_dotenv()  # does not override variables that are already set

logger = logging.getLogger(__name__)

DISCLAIMER = "Not legal advice. Confirm your dates with your DSO."

# Limits catch typos such as year 0206.
ReasonableDate = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))]


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.apply_schema()
    yield


app = FastAPI(title="International Student Career Navigator", lifespan=lifespan)


class OptTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_end_date: ReasonableDate
    dso_recommendation_date: ReasonableDate | None = None


class OptTimeline(BaseModel):
    id: int
    program_end_date: date
    dso_recommendation_date: date | None
    earliest_filing_date: date
    latest_filing_date: date
    created_at: datetime
    source_url: str = SOURCE_URL
    disclaimer: str = DISCLAIMER


@app.exception_handler(psycopg.OperationalError)
def database_unavailable(request: Request, exc: psycopg.OperationalError):
    # Log only the error type: the message can include connection details.
    logger.error("Database unavailable: %s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable."})


@app.post("/api/opt-timelines", status_code=201, summary="Work out OPT filing dates")
def create_opt_timeline(body: OptTimelineRequest) -> OptTimeline:
    """Calculate the post-completion OPT filing window, save it and return it."""
    try:
        window = opt_filing_window(body.program_end_date, body.dso_recommendation_date)
    except NoFilingWindowError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    timeline_id = db.save_opt_timeline(
        body.program_end_date, body.dso_recommendation_date, window
    )
    return OptTimeline(**db.get_opt_timeline(timeline_id))
