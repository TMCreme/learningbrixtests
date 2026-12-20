"""Fixtures for tests that log in as an existing Student account
(STUDENT_EMAIL / STUDENT_PASSWORD in .env; see tests/fixtures/role_accounts.py)."""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.role_accounts import existing_account
from tests.pages.login import login_as


@pytest.fixture(scope="session")
def student(backend_api: BackendAPI, settings: Settings) -> Credentials:
    return existing_account(backend_api, role="Student",
                            email=settings.student_email, password=settings.student_password)


@pytest.fixture
def student_page(page: Page, frontend_base_url: str, student: Credentials) -> Page:
    login_as(page, frontend_base_url, student)
    return page
