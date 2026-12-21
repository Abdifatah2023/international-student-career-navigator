"""Accounts and login: Argon2 password hashes and server-side sessions."""

import hashlib
import os
import secrets
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app import db
from app.default_checklist import DEFAULT_CHECKLIST

COOKIE_NAME = "session"
SESSION_LIFETIME = timedelta(days=7)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_hasher = PasswordHasher()
# Checked when the email is unknown, so both kinds of failed login take as long.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, AfterValidator(str.lower)]
    password: str = Field(min_length=8, max_length=128)


class User(BaseModel):
    id: int
    email: str


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def _start_session(response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    db.create_session(_hash_token(token), user_id, SESSION_LIFETIME)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        # Secure unless switched off for local http.
        secure=os.environ.get("COOKIE_SECURE", "true").lower() != "false",
    )


def current_user(session: Annotated[str | None, Cookie()] = None) -> User:
    row = db.get_session_user(_hash_token(session)) if session else None
    if row is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    return User(**row)


CurrentUser = Annotated[User, Depends(current_user)]


@router.post("/register", status_code=201, summary="Create an account and log in")
def register(body: Credentials, response: Response) -> User:
    try:
        user_id = db.create_user(
            body.email, hash_password(body.password), DEFAULT_CHECKLIST
        )
    except db.EmailTakenError as exc:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from exc
    _start_session(response, user_id)
    return User(id=user_id, email=body.email)


@router.post("/login", summary="Log in")
def login(body: Credentials, response: Response) -> User:
    row = db.get_user_by_email(body.email)
    try:
        _hasher.verify(row["password_hash"] if row else _DUMMY_HASH, body.password)
    except VerifyMismatchError:
        row = None
    if row is None:
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    _start_session(response, row["id"])
    return User(id=row["id"], email=row["email"])


@router.post("/logout", status_code=204, summary="Log out")
def logout(response: Response, session: Annotated[str | None, Cookie()] = None) -> None:
    if session:
        db.delete_session(_hash_token(session))
    response.delete_cookie(COOKIE_NAME)


@router.get("/me", summary="Show who is logged in")
def me(user: CurrentUser) -> User:
    return user
