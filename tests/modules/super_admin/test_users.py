"""SuperAdmin → Users (/module/users) — read-only, no provisioned school needed.

Existing users are read dynamically via the API (245+ real users already on
this backend) rather than hardcoded, so this doesn't rot as fixture data
changes.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.pages.login import login_as
from tests.pages.super_admin.users import UsersPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def users_page(page, frontend_base_url: str, superadmin: Credentials) -> UsersPage:
    login_as(page, frontend_base_url, superadmin)
    return UsersPage(page, frontend_base_url).open()


@pytest.fixture
def two_existing_users(backend_api: BackendAPI, superadmin: Credentials) -> tuple[str, str]:
    res = backend_api.get("/users/all", token=superadmin.access_token)
    if res.status_code >= 400:
        pytest.skip(f"Could not list users: {res.status_code} {res.text[:200]}")
    users = res.json()
    emails = [u["email"] for u in users if u.get("email")]
    if len(emails) < 2:
        pytest.skip("Need at least 2 existing users on the backend to test search filtering.")
    return emails[0], emails[1]


def test_search_filters_to_matching_user(
    users_page: UsersPage, two_existing_users: tuple[str, str]
) -> None:
    target, other = two_existing_users

    users_page.search(target)
    expect(users_page.find_row(target)).to_be_visible(timeout=10_000)
    expect(users_page.page.get_by_role("row").filter(has_text=other)).to_have_count(0, timeout=10_000)


def test_clearing_search_restores_full_list(
    users_page: UsersPage, two_existing_users: tuple[str, str]
) -> None:
    target, other = two_existing_users

    users_page.search(target)
    expect(users_page.find_row(target)).to_be_visible(timeout=10_000)

    users_page.search("")
    expect(users_page.find_row(target)).to_be_visible(timeout=10_000)
    expect(users_page.find_row(other)).to_be_visible(timeout=10_000)
