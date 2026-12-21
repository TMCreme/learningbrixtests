"""Fixtures for tests that log in as an existing Library Admin account
(LIBRARIAN_EMAIL / LIBRARIAN_PASSWORD in .env; see tests/fixtures/role_accounts.py)."""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.role_accounts import existing_account
from tests.pages.login import login_as


@pytest.fixture(scope="session")
def librarian(backend_api: BackendAPI, settings: Settings) -> Credentials:
    return existing_account(backend_api, role="Librarian",
                            email=settings.librarian_email, password=settings.librarian_password)


@pytest.fixture
def librarian_page(page: Page, frontend_base_url: str, librarian: Credentials) -> Page:
    login_as(page, frontend_base_url, librarian)
    return page
