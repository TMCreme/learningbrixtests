"""Fixtures for tests that log in as an existing Student account.

The suite cannot create its own Student while the backend's email sending
fails (see the QA incident report), so these tests use the account named by
STUDENT_EMAIL / STUDENT_PASSWORD in .env and are skipped when it is unset.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI, BackendAPIError, Credentials
from tests.pages.login import login_as


@pytest.fixture(scope="session")
def student(backend_api: BackendAPI, settings: Settings) -> Credentials:
    if not (settings.student_email and settings.student_password):
        pytest.skip("STUDENT_EMAIL / STUDENT_PASSWORD are not set in .env.")
    try:
        backend_api.login(settings.student_email, settings.student_password)
    except BackendAPIError as exc:
        # An expired school subscription blocks every login at that school
        # (403 SUBSCRIPTION_EXPIRED). That is the environment, not the page
        # under test, so it skips with the reason rather than failing.
        if "SUBSCRIPTION_EXPIRED" in str(exc):
            pytest.skip(f"The student's school subscription has expired: {exc}")
        raise
    return Credentials(email=settings.student_email, password=settings.student_password,
                       role_name="Student")


@pytest.fixture
def student_page(page: Page, frontend_base_url: str, student: Credentials) -> Page:
    login_as(page, frontend_base_url, student)
    return page
