"""Shared fixtures for SuperAdmin-impersonation tests against a real school.

Several tests in this package reach People/Academics/Account/Library module
screens that are otherwise only reachable via a provisioned SchoolAdmin
session — blocked here by the backend QA-mode issue (see the incident
report). "View School" impersonation reaches the exact same screens against
an already-existing real school instead, so ``lincoln_main_branch`` is the
one entry point every one of those tests shares.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import Credentials
from tests.pages.login import login_as
from tests.pages.school_admin.branches import BranchesPage
from tests.pages.super_admin.schools import SchoolsPage

TARGET_SCHOOL = "Lincoln International School"
TARGET_BRANCH = "Main"


@pytest.fixture
def lincoln_main_branch(page: Page, frontend_base_url: str, superadmin: Credentials) -> Page:
    login_as(page, frontend_base_url, superadmin)
    schools_page = SchoolsPage(page, frontend_base_url).open()
    schools_page.view_school(TARGET_SCHOOL)
    BranchesPage(page, frontend_base_url).select_branch(TARGET_BRANCH)
    return page


def first_row_name(page: Page, column_index: int, column_count: int) -> str:
    """The name in a table's first data row, for the given name column.

    Several of these list screens' own data lags visibly behind their stat
    tiles — real rows can take a few seconds longer to arrive after a fresh
    branch selection, during which the table renders a one-cell "empty"
    placeholder row instead. Waiting for the real column count (rather than
    just "a first row exists") is what actually waits out that race.

    The name cell can also render an avatar-initials badge ("PS") stacked
    above the full name ("Petunia Serwaa") with no separating markup other
    than a line break, so ``inner_text()`` returns both lines — only the
    last is the name.
    """
    first_row = page.locator("table tbody tr").first
    cells = first_row.get_by_role("cell")
    expect(cells).to_have_count(column_count, timeout=20_000)
    lines = [line.strip() for line in cells.nth(column_index).inner_text().splitlines() if line.strip()]
    assert lines, "First row's name cell was empty"
    return lines[-1]
