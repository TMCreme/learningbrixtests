"""Fast Guardian sweep: log in as a real Guardian, open every page their sidebar
offers, and check each one loads cleanly. A second test checks the sidebar
offers no staff-only pages.

The route list is read from the guardian's own sidebar (role permissions and
the school's feature pack decide it). What counts as a broken page:
tests/flows/page_sweep.py. Read-only.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.flows.page_sweep import PageSweep, sidebar_routes

pytestmark = pytest.mark.guardian

# Frontend issues already reported. Opened and printed, but they do not fail
# the sweep. Remove an entry once its fix ships.
KNOWN_ISSUES: dict[str, str] = {}

FORWARDS = {"messages": "messages/inbox"}

# Responses a page is built to receive and handles itself.
EXPECTED_HTTP: dict[str, list[str]] = {}

NOT_FOR_GUARDIANS = {
    "school_admin_dashboard": "School Admin Dashboard",
    "access_roles": "Access Roles",
    "audit_trails": "Audit Trails",
    "config": "Configuration",
    "notification_config": "Notification Config",
    "academic_year_and_term": "Academic Year & Term",
    "staff": "Staff",
    "staff_payroll": "Staff Payroll",
    "employee_benefit": "Employee Benefits",
    "tax_config": "Tax Config",
    "ledger": "Ledger",
    "payment_accounts": "Payment Accounts",
    "income_and_expenses": "Income & Expenses",
    "assessment_score": "Assessment & Scores",
    "assessment_category": "Assessment Category",
    "attendance": "Attendance",
    "pending_requests": "Pending Requests",
    "families": "Families",
}


def test_every_guardian_page_loads(guardian_page: Page, frontend_base_url: str) -> None:
    routes = sidebar_routes(guardian_page, frontend_base_url)
    assert routes, "The Guardian's sidebar shows no pages at all."
    print(f"\nGuardian sidebar: {', '.join(f'{k} (/module/{v})' for k, v in routes.items())}")
    PageSweep(guardian_page, frontend_base_url, forwards=FORWARDS,
              expected_http=EXPECTED_HTTP).run(
        routes, known_issues=KNOWN_ISSUES, who="Guardian"
    )


def test_guardian_sidebar_hides_staff_pages(guardian_page: Page, frontend_base_url: str) -> None:
    shown = set(sidebar_routes(guardian_page, frontend_base_url).values())
    leaked = [f"{name} (/module/{route})" for route, name in NOT_FOR_GUARDIANS.items() if route in shown]
    assert not leaked, "A Guardian's sidebar offers staff-only pages:\n  " + "\n  ".join(leaked)
