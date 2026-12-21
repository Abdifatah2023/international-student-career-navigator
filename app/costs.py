"""Cost log: what each of a user's LLM calls used and cost."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from app import db
from app.auth import CurrentUser

MAX_CALLS_SHOWN = 20

router = APIRouter(prefix="/api/llm-calls", tags=["cost log"])


class Call(BaseModel):
    called_at: datetime
    provider: str
    model: str
    succeeded: bool
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None


class CostLog(BaseModel):
    calls: int
    cost_usd: float
    calls_without_cost: int  # failed calls, or a price that is not set
    latest: list[Call]


@router.get("", summary="Show my LLM calls and their estimated cost")
def cost_log(user: CurrentUser) -> CostLog:
    return CostLog(
        **db.total_llm_calls(user.id),
        latest=[Call(**row) for row in db.list_llm_calls(user.id, MAX_CALLS_SHOWN)],
    )
