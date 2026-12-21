"""Application setup: routes, error handling and the static web page."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import auth, checklist, costs, db, deadlines, employers, qa

load_dotenv()  # does not override variables that are already set

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.apply_schema()
    yield


app = FastAPI(title="International Student Career Navigator", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(checklist.router)
app.include_router(deadlines.router)
app.include_router(employers.router)
app.include_router(costs.router)
app.include_router(qa.router)


@app.middleware("http")
async def block_cross_site_writes(request: Request, call_next):
    """Stop other websites from using a logged-in visitor's cookie (CSRF)."""
    origin = request.headers.get("origin")
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and origin is not None
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        return JSONResponse(
            status_code=403, content={"detail": "Cross-site request blocked."}
        )
    return await call_next(request)


@app.exception_handler(psycopg.OperationalError)
def database_unavailable(request: Request, exc: psycopg.OperationalError):
    # Log only the error type: the message can include connection details.
    logger.error("Database unavailable: %s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable."})


# Last, so the API routes above are matched first.
app.mount(
    "/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="web"
)
