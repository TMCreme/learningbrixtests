"""Governance → Audit Trails (/module/audit_trails), via SuperAdmin impersonation.

Read-only: reads the real audit log already on Lincoln International
School's Main branch. The action/period filters are antd Selects that hit
the exact same shape as the original school-creation bug (see the incident
report) — fixed here the same way, in AuditTrailsPage itself rather than
duplicated in this test.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.pages.governance.audit_trails import (
    ALL_ACTIONS_OPTION,
    DRAWER_AFFECTED_RESOURCE,
    AuditTrailsPage,
)

pytestmark = pytest.mark.super_admin


def test_search_filter_and_detail_drawer(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    audit = AuditTrailsPage(lincoln_main_branch, frontend_base_url)
    audit.open()
    audit.expect_loaded()
    audit.expect_no_load_failure()

    # The first page's own real data, not seeded — "subjects" shows up from
    # the test_subjects.py run earlier searching this same branch.
    audit.search("subjects")
    row = audit.log_row("subjects")
    expect(row).to_be_visible(timeout=15_000)

    # Re-selecting the filter bar's own default option: every row on this
    # branch so far is a CREATE, so this both exercises the antd dropdown fix
    # and keeps the match from the search above.
    audit.filter_by_action(ALL_ACTIONS_OPTION)
    expect(row).to_be_visible(timeout=15_000)

    drawer = audit.open_details(row)
    expect(drawer).to_be_visible()
    expect(audit.drawer_value(DRAWER_AFFECTED_RESOURCE)).to_be_visible(timeout=10_000)
    audit.close_drawer()
