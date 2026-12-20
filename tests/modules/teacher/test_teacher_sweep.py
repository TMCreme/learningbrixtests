"""Fast Teacher sweep: log in as a real Teacher, open every page their sidebar
offers, and check each one loads cleanly. A second test checks the sidebar does
not offer admin-only pages.

The route list is read from the teacher's own sidebar: what a Teacher sees
depends on the role's permissions and the school's feature pack, both on the
backend. What counts as a broken page: tests/flows/page_sweep.py. Read-only.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.flows.page_sweep import PageSweep, sidebar_routes

pytestmark = pytest.mark.teacher

# Frontend issues already reported. Opened and printed, but they do not fail
# the sweep. Remove an entry once its fix ships.
KNOWN_ISSUES: dict[str, str] = {}

FORWARDS = {"messages": "messages/inbox"}

# Responses a page is built to receive and handles itself.
EXPECTED_HTTP: dict[str, list[str]] = {}

# Admin consoles a Teacher role should hold no permission for. Any of them in a
# Teacher's sidebar is a leak.
ADMIN_ONLY = {
    "school_admin_dashboard": "School Admin Dashboard",
    "access_roles": "Access Roles",
    "audit_trails": "Audit Trails",
    "config": "Configuration",
    "notification_config": "Notification Config",
    "academic_year_and_term": "Academic Year & Term",
    "staff_payroll": "Staff Payroll",
    "employee_benefit": "Employee Benefits",
    "benefit_item": "Benefit Items",
    "benefit_band": "Benefits Band",
    "tax_config": "Tax Config",
    "net_to_gross": "Net-to-Gross",
    "ledger": "Ledger",
    "payment_accounts": "Payment Accounts",
}


def test_every_teacher_page_loads(teacher_page: Page, frontend_base_url: str) -> None:
    routes = sidebar_routes(teacher_page, frontend_base_url)
    assert routes, "The Teacher's sidebar shows no pages at all."
    print(f"\nTeacher sidebar: {', '.join(f'{k} (/module/{v})' for k, v in routes.items())}")
    PageSweep(teacher_page, frontend_base_url, forwards=FORWARDS,
              expected_http=EXPECTED_HTTP).run(
        routes, known_issues=KNOWN_ISSUES, who="Teacher"
    )


def test_teacher_sidebar_hides_admin_pages(teacher_page: Page, frontend_base_url: str) -> None:
    shown = set(sidebar_routes(teacher_page, frontend_base_url).values())
    leaked = [f"{name} (/module/{route})" for route, name in ADMIN_ONLY.items() if route in shown]
    assert not leaked, "A Teacher's sidebar offers admin-only pages:\n  " + "\n  ".join(leaked)
