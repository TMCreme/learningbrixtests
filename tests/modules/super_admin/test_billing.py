"""SuperAdmin → Subscription Billing (/module/feature_flag/billing).

Read-only: searches and status-filters the real schools already on the
backend rather than creating anything. The status filter also doubles as a
second, independent check of the antd combobox fix in tests/pages/base.py.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.pages.login import login_as
from tests.pages.super_admin.billing import BillingPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def billing_page(page, frontend_base_url: str, superadmin: Credentials) -> BillingPage:
    login_as(page, frontend_base_url, superadmin)
    return BillingPage(page, frontend_base_url).open()


@pytest.fixture
def two_existing_schools(backend_api: BackendAPI, superadmin: Credentials) -> tuple[str, str]:
    schools = backend_api.list_schools(token=superadmin.access_token)
    names = [s["name"] for s in schools if s.get("name")]
    if len(names) < 2:
        pytest.skip("Need at least 2 existing schools on the backend to test search filtering.")
    return names[0], names[1]


def test_search_filters_to_matching_school(
    billing_page: BillingPage, two_existing_schools: tuple[str, str]
) -> None:
    target, other = two_existing_schools

    billing_page.search(target)
    expect(billing_page.school_row(target)).to_be_visible(timeout=10_000)
    expect(billing_page.page.get_by_role("row").filter(has_text=other)).to_have_count(0, timeout=10_000)


def test_status_filter_excludes_other_statuses(billing_page: BillingPage) -> None:
    billing_page.filter_by_status("Expired")
    rows = billing_page.page.get_by_role("row").filter(has_text="Active")
    expect(rows).to_have_count(0, timeout=10_000)
