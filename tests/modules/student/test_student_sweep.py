"""Fast Student sweep: log in as a real Student, open every page their sidebar
offers, and check each one loads cleanly.

The route list is read from the student's own sidebar rather than hardcoded:
what a Student sees depends on their role's permissions and their school's
feature pack, both of which live on the backend. A second test checks the
sidebar does not offer pages meant for staff.

What counts as a broken page: tests/flows/page_sweep.py. Strictly read-only.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page

from tests.flows.page_sweep import PageSweep
from tests.pages.base import goto_module

pytestmark = pytest.mark.student

# Frontend issues already reported. Opened and printed, but they do not fail
# the sweep. Remove an entry once its fix ships.
KNOWN_ISSUES: dict[str, str] = {
    "lessons": "filters ask for the staff list (/teacher/) and /subjects/ as a Student, "
               "get 403, and Promise.all drops every filter list, classes included "
               "(lessons/page.tsx loadFilters)",
}

FORWARDS = {"messages": "messages/inbox"}

# Responses a page is built to receive. My Family answers 404 when the student
# is not linked to a family, and families/me/page.tsx shows its "no family"
# state for exactly that status.
EXPECTED_HTTP = {"families/me": ["404 GET /api/v1/families/me"]}

# Collapsed sidebar groups (NavDropdown) render their links only once opened;
# the chevron turns (rotate-180) when a group is open.
COLLAPSED_GROUP = "nav button:has(svg.lucide-chevron-down:not(.rotate-180))"
SIDEBAR_LINK = 'nav a[href^="/module/"]'

# Pages for staff only. The first three are hidden from Students by name in
# nav-config.tsx (excludeRoles); the rest are admin consoles a Student role
# should hold no permission for. Any of them in a Student's sidebar is a leak.
STAFF_ONLY = {
    "families": "Families (all families in the school)",
    "reports": "Reports: Settings & Generate",
    "reports/runs": "Reports: Report Runs",
    "staff": "Staff",
    "staff_payroll": "Staff Payroll",
    "employee_benefit": "Employee Benefits",
    "fees": "Fee Management",
    "ledger": "Ledger",
    "access_roles": "Access Roles",
    "audit_trails": "Audit Trails",
    "config": "Configuration",
    "school_admin_dashboard": "School Admin Dashboard",
}


def sidebar_routes(page: Page, frontend_base_url: str) -> dict[str, str]:
    """label → route for every link in the signed-in user's sidebar."""
    goto_module(page, frontend_base_url, "home")
    page.locator(SIDEBAR_LINK).first.wait_for(state="visible", timeout=30_000)
    for _ in range(30):  # one group per pass; each click re-renders the nav
        collapsed = page.locator(COLLAPSED_GROUP)
        if not collapsed.count():
            break
        collapsed.first.click()
    routes: dict[str, str] = {}
    for link in page.locator(SIDEBAR_LINK).all():
        route = link.get_attribute("href").split("?")[0].removeprefix("/module/").rstrip("/")
        label = re.sub(r"\s+", " ", link.inner_text()).strip() or route
        routes.setdefault(label, route)
    return routes


def test_every_student_page_loads(student_page: Page, frontend_base_url: str) -> None:
    routes = sidebar_routes(student_page, frontend_base_url)
    assert routes, "The Student's sidebar shows no pages at all."
    print(f"\nStudent sidebar: {', '.join(f'{k} (/module/{v})' for k, v in routes.items())}")
    PageSweep(student_page, frontend_base_url, forwards=FORWARDS,
              expected_http=EXPECTED_HTTP).run(
        routes, known_issues=KNOWN_ISSUES, who="Student"
    )


def test_student_sidebar_hides_staff_pages(student_page: Page, frontend_base_url: str) -> None:
    shown = set(sidebar_routes(student_page, frontend_base_url).values())
    leaked = [f"{name} (/module/{route})" for route, name in STAFF_ONLY.items() if route in shown]
    assert not leaked, "A Student's sidebar offers staff-only pages:\n  " + "\n  ".join(leaked)
