"""Academics → Subjects (/module/subjects), via SuperAdmin impersonation.

Read-only: searches a real subject already on Lincoln International School's
Main branch (e.g. "English") rather than creating one. See conftest.py for
why impersonation is the entry point here instead of a provisioned school.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.pages.academics.subjects import SubjectsPage

pytestmark = pytest.mark.super_admin


def test_search_filters_to_matching_subject(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    subjects = SubjectsPage(lincoln_main_branch, frontend_base_url).open()
    subjects.expect_no_load_failure()

    # The table's own data lags visibly behind its stat tiles — a fresh page
    # load can render a one-cell "empty" placeholder row briefly first, so
    # this waits for a second real cell (Date Added) before trusting the name.
    first_row = lincoln_main_branch.locator("table tbody tr").first
    expect(first_row.get_by_role("cell").nth(1)).to_be_visible(timeout=20_000)
    name = first_row.get_by_role("cell").nth(0).inner_text().strip()
    assert name, "First subject row's name cell was empty"

    subjects.search(name)
    expect(subjects.find_row(name)).to_be_visible(timeout=15_000)
