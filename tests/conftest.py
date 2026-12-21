"""API tests use a throwaway database, so they never touch development data."""

import os
import uuid

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo


@pytest.fixture(scope="session")
def client():
    load_dotenv()
    os.environ["COOKIE_SECURE"] = "false"  # the test client uses plain http
    os.environ["LLM_PROVIDER"] = "fake"  # tests never call a real model
    dev_url = os.environ["DATABASE_URL"]
    name = f"navigator_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(dev_url, autocommit=True, connect_timeout=5) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        os.environ["DATABASE_URL"] = make_conninfo(dev_url, dbname=name)
        try:
            from app.main import app

            with TestClient(app) as test_client:
                yield test_client
        finally:
            os.environ["DATABASE_URL"] = dev_url
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture
def new_user(client):
    """Return a function that registers a user and gives back their own client."""

    def register():
        browser = TestClient(client.app)
        response = browser.post(
            "/api/auth/register",
            json={
                "email": f"student-{uuid.uuid4().hex[:8]}@example.com",
                "password": "demo-password",
            },
        )
        assert response.status_code == 201
        browser.email = response.json()["email"]
        return browser

    return register
