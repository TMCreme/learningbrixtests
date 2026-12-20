"""Fast SchoolAdmin sweep: open every page a SchoolAdmin's sidebar offers and
check each one loads cleanly.

Reached through SuperAdmin "View School" impersonation of Lincoln International
School's Main branch, which lands in the same SchoolAdmin console a real
SchoolAdmin gets — so this runs without a SchoolAdmin login and without the
blocked school-provisioning path.

What counts as a broken page: tests/flows/page_sweep.py. Strictly read-only.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.flows.page_sweep import PageSweep

pytestmark = [pytest.mark.super_admin, pytest.mark.school_admin]

# Every sidebar entry a SchoolAdmin sees once a branch is selected
# (smsfrontend: components/common/SideNavigation/nav-config.tsx). Entries gated
# to other roles (My Family, Fees & Billing, Change Request) are left out.
SCHOOL_ADMIN_ROUTES: dict[str, str] = {
    # General
    "Community": "community",
    "Groups": "groups",
    "Messages": "messages",
    "Notifications": "notifications",
    # People
    "Home": "home",
    "Admin Dashboard": "dashboard",
    "Students": "students",
    "Staff": "staff",
    "Guardians": "guardians",
    "Families": "families",
    # Academics
    "Subject & Topic": "subjects",
    "Syllabus": "syllabus",
    "Lessons": "lessons",
    "Classes & Timetables": "classes_and_timetables",
    "Activity Centre": "activity_centre",
    "Student Timetable": "student_timetables",
    "Student Scores": "student_assessment_score",
    "Assessment Category": "assessment_category",
    "Assessment & Scores": "assessment_score",
    "Attendance": "attendance",
    # Reports
    "Settings & Generate": "reports",
    "Report Runs": "reports/runs",
    # Incidents
    "Incidents Reporting": "incidents_reporting",
    # Account
    "Financial Reports": "finance_reports",
    "Fee Management": "fees",
    "Fee Report": "fee_report",
    "Fee Balances": "fee_balances",
    "Fee Invoices": "fee_invoices",
    "Income & Expenses": "income_and_expenses",
    "Payment Accounts": "payment_accounts",
    "Asset Register": "asset_register",
    "Ledger": "ledger",
    # Payroll
    "Benefit Items": "benefit_item",
    "Benefits Band": "benefit_band",
    "Employee Benefits": "employee_benefit",
    "Tax Config": "tax_config",
    "Net-to-Gross": "net_to_gross",
    "Staff Payroll": "staff_payroll",
    # Library
    "Statistics": "statistics",
    "Book Categories": "categories",
    "Catalogue": "catalogue",
    "Returns & Renewals": "requests_and_renewals",
    # Change requests
    "Pending Requests": "pending_requests",
    # School-level pages, opened last: School Admin Dashboard (the Branches
    # page) clears the selected branch, and every branch-level page opened
    # after it fails with 400 "Branch ID is required".
    "School Admin Dashboard": "school_admin_dashboard",
    # Governance
    "Reminders": "reminders",
    "Configuration": "config",
    "Notification Config": "notification_config",
    "Access Roles": "access_roles",
    "Audit Trails": "audit_trails",
    "Academic Year & Term": "academic_year_and_term",
}

# Frontend issues already reported (see the QA incident report). These pages are
# still opened and their problems printed, but they do not fail the sweep, so a
# *new* broken page stands out. Remove an entry once its fix ships.
KNOWN_ISSUES = {
    "student_assessment_score": "student-only page in the SchoolAdmin sidebar: calls "
                                "/assessments/*/me, which answer 403 for a SchoolAdmin",
    "student_timetables": "student-only page in the SchoolAdmin sidebar: needs a student "
                          "profile, so a SchoolAdmin gets 'No student profile found'",
    "assessment_category": "intermittent: can fetch before the saved branch is restored, "
                           "gets 400 'Branch ID is required' and never retries",
}

# Routes that forward to a sub-page of their own on load.
FORWARDS = {"messages": "messages/inbox"}


def test_every_school_admin_page_loads(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    PageSweep(lincoln_main_branch, frontend_base_url, forwards=FORWARDS).run(
        SCHOOL_ADMIN_ROUTES, known_issues=KNOWN_ISSUES, who="SchoolAdmin"
    )
