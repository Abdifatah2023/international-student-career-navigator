"""Deadline tracker. Stores the dates a student enters and works out the rest."""

from dataclasses import asdict
from datetime import date
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import db
from app.auth import CurrentUser
from app.deadline_rules import NoFilingWindowError, StudentDates, deadlines_for

DISCLAIMER = "Not legal advice. Confirm your dates with your DSO."

router = APIRouter(prefix="/api/deadlines", tags=["deadlines"])

# Limits catch typos such as year 0206.
ReasonableDate = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))]


class DatesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_end_date: ReasonableDate | None = None
    opt_recommendation_date: ReasonableDate | None = None
    opt_end_date: ReasonableDate | None = None
    stem_recommendation_date: ReasonableDate | None = None

    @model_validator(mode="after")
    def check_dates_fit_together(self) -> Self:
        if self.opt_recommendation_date and not self.program_end_date:
            raise ValueError("Enter your program end date as well.")
        if self.stem_recommendation_date and not self.opt_end_date:
            raise ValueError("Enter your OPT end date as well.")
        if (
            self.program_end_date
            and self.opt_end_date
            and self.opt_end_date <= self.program_end_date
        ):
            raise ValueError("Your OPT end date must be after your program end date.")
        return self


class DatesOut(BaseModel):
    program_end_date: date | None
    opt_recommendation_date: date | None
    opt_end_date: date | None
    stem_recommendation_date: date | None


class DeadlineOut(BaseModel):
    key: str
    label: str
    date: date
    source_url: str


class Tracker(BaseModel):
    dates: DatesOut
    deadlines: list[DeadlineOut]
    disclaimer: str = DISCLAIMER


def _tracker(dates: StudentDates) -> Tracker:
    return Tracker(
        dates=DatesOut(**asdict(dates)),
        deadlines=[DeadlineOut(**asdict(d)) for d in deadlines_for(dates)],
    )


@router.get("", summary="Show my dates and deadlines")
def get_deadlines(user: CurrentUser) -> Tracker:
    return _tracker(StudentDates(**(db.get_student_dates(user.id) or {})))


@router.put("", summary="Replace my dates and work out the deadlines")
def put_deadlines(body: DatesIn, user: CurrentUser) -> Tracker:
    """A date that is left out or null is cleared."""
    try:
        tracker = _tracker(StudentDates(**body.model_dump()))
    except NoFilingWindowError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.save_student_dates(user.id, body.model_dump())
    return tracker
