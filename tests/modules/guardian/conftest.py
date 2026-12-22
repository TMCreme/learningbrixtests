"""Fixtures for tests that log in as an existing Guardian account
(GUARDIAN_EMAIL / GUARDIAN_PASSWORD in .env; see tests/fixtures/role_accounts.py)."""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.role_accounts import existing_account
from tests.pages.login import login_as


@pytest.fixture(scope="session")
def guardian(backend_api: BackendAPI, settings: Settings) -> Credentials:
    return existing_account(backend_api, role="Guardian",
                            email=settings.guardian_email, password=settings.guardian_password)


@pytest.fixture
def guardian_page(page: Page, frontend_base_url: str, guardian: Credentials) -> Page:
    login_as(page, frontend_base_url, guardian)
    return page


@pytest.fixture
def guardian_token(backend_api: BackendAPI, guardian: Credentials) -> str:
    return backend_api.login(guardian.email, guardian.password)["access_token"]
