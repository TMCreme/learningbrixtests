"""Fast Librarian sweep: log in as a real Library Admin, open every page their
sidebar offers, and check each one loads cleanly. A second test checks the
sidebar offers no pages outside the library and the general pages.

The route list is read from the librarian's own sidebar: what a Library Admin
sees depends on the role's permissions and the school's feature pack, both on
the backend. What counts as a broken page: tests/flows/page_sweep.py. Read-only.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.flows.page_sweep import PageSweep, sidebar_routes

pytestmark = pytest.mark.librarian

# Frontend issues already reported. Opened and printed, but they do not fail
# the sweep. Remove an entry once its fix ships.
KNOWN_ISSUES: dict[str, str] = {}

FORWARDS = {"messages": "messages/inbox"}

# Responses a page is built to receive and handles itself.
EXPECTED_HTTP: dict[str, list[str]] = {}

# Consoles a Library Admin should hold no permission for. Any of them in the
# sidebar is a leak. The role (Lincoln's "Library Admin", id 34) may READ
# students, staff, guardians and classes & timetables, and MANAGES book
# categories, catalogue, statistics and returns & renewals, so those are fine.
NOT_FOR_LIBRARIANS = {
    "school_admin_dashboard": "School Admin Dashboard",
    "access_roles": "Access Roles",
    "audit_trails": "Audit Trails",
    "config": "Configuration",
    "notification_config": "Notification Config",
    "academic_year_and_term": "Academic Year & Term",
    "staff_payroll": "Staff Payroll",
    "employee_benefit": "Employee Benefits",
    "tax_config": "Tax Config",
    "fees": "Fee Management",
    "ledger": "Ledger",
    "payment_accounts": "Payment Accounts",
    "assessment_score": "Assessment & Scores",
    "attendance": "Attendance",
}


def test_every_librarian_page_loads(librarian_page: Page, frontend_base_url: str) -> None:
    routes = sidebar_routes(librarian_page, frontend_base_url)
    assert routes, "The Library Admin's sidebar shows no pages at all."
    print(f"\nLibrarian sidebar: {', '.join(f'{k} (/module/{v})' for k, v in routes.items())}")
    PageSweep(librarian_page, frontend_base_url, forwards=FORWARDS,
              expected_http=EXPECTED_HTTP).run(
        routes, known_issues=KNOWN_ISSUES, who="Library Admin"
    )


def test_librarian_sidebar_hides_unrelated_pages(librarian_page: Page, frontend_base_url: str) -> None:
    shown = set(sidebar_routes(librarian_page, frontend_base_url).values())
    leaked = [f"{name} (/module/{route})" for route, name in NOT_FOR_LIBRARIANS.items() if route in shown]
    assert not leaked, "A Library Admin's sidebar offers unrelated pages:\n  " + "\n  ".join(leaked)
