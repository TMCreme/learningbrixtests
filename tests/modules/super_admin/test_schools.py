"""SuperAdmin → Manage Schools (/module/schools).

Read-only coverage: ``SchoolsPage.search`` had no test at all, and exercising
it against whatever schools already exist on the backend needs no
``provisioned_school`` (so, like test_feature_flag.py, it runs fine with
backend QA mode off). Existing schools are read dynamically via the API
rather than hardcoded, so this doesn't rot if the fixture data changes.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.pages.login import login_as
from tests.pages.super_admin.schools import SchoolsPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def schools_page(page, frontend_base_url: str, superadmin: Credentials) -> SchoolsPage:
    login_as(page, frontend_base_url, superadmin)
    return SchoolsPage(page, frontend_base_url).open()


@pytest.fixture
def two_existing_schools(backend_api: BackendAPI, superadmin: Credentials) -> tuple[str, str]:
    schools = backend_api.list_schools(token=superadmin.access_token)
    names = [s["name"] for s in schools if s.get("name")]
    if len(names) < 2:
        pytest.skip("Need at least 2 existing schools on the backend to test search filtering.")
    return names[0], names[1]


def test_search_filters_to_matching_school(
    schools_page: SchoolsPage, two_existing_schools: tuple[str, str]
) -> None:
    target, other = two_existing_schools

    schools_page.search(target)
    expect(schools_page.find_row(target)).to_be_visible(timeout=10_000)
    expect(
        schools_page.page.get_by_role("row").filter(has_text=other)
    ).to_have_count(0, timeout=10_000)


@pytest.mark.parametrize(("status", "is_active"), [("Active", True), ("Deactivated", False)])
def test_status_filter_matches_backend_status(
    schools_page: SchoolsPage,
    backend_api: BackendAPI,
    superadmin: Credentials,
    status: str,
    is_active: bool,
) -> None:
    """The status filter shows exactly the schools whose is_active matches.

    Compared against the backend's own is_active flag rather than hardcoded
    names. Until Dec 20, 2026 the frontend hardcoded this filter ("Active" kept
    every school, "Deactivated" none); it now uses is_active. With no
    deactivated school on the backend the "Deactivated" case only proves the
    list empties.
    """
    schools = [s for s in backend_api.list_schools(token=superadmin.access_token) if s.get("name")]
    if not schools:
        pytest.skip("No schools on the backend to filter.")

    schools_page.filter_by_status(status)
    for school in schools:
        name = school["name"].strip()
        row = schools_page.page.get_by_role("row").filter(has_text=name)
        if bool(school.get("is_active")) == is_active:
            expect(row.first).to_be_visible(timeout=10_000)
        else:
            expect(row).to_have_count(0, timeout=10_000)


def test_clearing_search_restores_full_list(
    schools_page: SchoolsPage, two_existing_schools: tuple[str, str]
) -> None:
    target, other = two_existing_schools

    schools_page.search(target)
    expect(schools_page.find_row(target)).to_be_visible(timeout=10_000)

    schools_page.search("")
    expect(schools_page.find_row(target)).to_be_visible(timeout=10_000)
    expect(schools_page.find_row(other)).to_be_visible(timeout=10_000)
