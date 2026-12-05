"""Fast SchoolAdmin sweep: open every page a SchoolAdmin's sidebar offers and
check each one loads cleanly.

Reached through SuperAdmin "View School" impersonation of Lincoln International
School's Main branch, which lands in the same SchoolAdmin console a real
SchoolAdmin gets — so this runs without a SchoolAdmin login and without the
blocked school-provisioning path.

One login, one pass over every route, and every problem collected and reported
together at the end, rather than one test (and one login) per page.

A page counts as broken when any of these happen while it loads:
  * it redirects away (to /unauthorized, the login page, or another route)
  * it renders the app's PageError panel ("Failed to load …")
  * the browser throws an uncaught JavaScript error
  * the backend answers a request with a 4xx or 5xx, or never answers it

Strictly read-only: pages are only opened, never edited.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Response

from tests.pages.base import goto_module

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

# PageError (components/common/PageError.tsx) is the only element in the app
# drawn on this tinted destructive circle.
PAGE_ERROR = '[class*="bg-destructive/10"]'
HEADING = "main h1, main h2, main h3, h1, h2"
# Time for a page's own data requests to land after its heading renders, so a
# late PageError or failed request is still caught on this page. A page that
# fails the first pass is reopened once with the longer wait: against the slow
# Heroku backend, 16 of 50 pages showed "Failed to load" in one fast pass, yet
# every one loaded cleanly when reopened alone.
SETTLE_MS = 3_000
RECHECK_SETTLE_MS = 8_000


def test_every_school_admin_page_loads(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    page = lincoln_main_branch
    current: dict[str, list[str]] = {"js": [], "http": []}

    def on_page_error(error) -> None:
        current["js"].append(str(error).splitlines()[0][:160])

    def on_response(response: Response) -> None:
        if "/api/" in response.url and response.status >= 400:
            path = re.sub(r"^https?://[^/]+", "", response.url).split("?")[0]
            current["http"].append(f"{response.status} {response.request.method} {path}")

    def on_request_failed(request) -> None:
        # ERR_ABORTED is the browser cancelling in-flight requests (including
        # the always-open notifications stream) when the sweep navigates on.
        if "/api/" in request.url and "ERR_ABORTED" not in str(request.failure):
            path = re.sub(r"^https?://[^/]+", "", request.url).split("?")[0]
            current["http"].append(f"no response ({request.failure}) {request.method} {path}")

    page.on("pageerror", on_page_error)
    page.on("response", on_response)
    page.on("requestfailed", on_request_failed)

    def check(route: str, settle_ms: int) -> list[str]:
        current["js"].clear()
        current["http"].clear()
        found: list[str] = []
        try:
            goto_module(page, frontend_base_url, route)
            page.locator(HEADING).first.wait_for(state="visible", timeout=20_000)
            page.wait_for_timeout(settle_ms)
        except Exception as exc:  # noqa: BLE001 — record and keep sweeping
            found.append(f"did not render a heading ({type(exc).__name__})")

        path = re.sub(r"^https?://[^/]+", "", page.url).split("?")[0].rstrip("/")
        if path not in (f"/module/{route}", f"/module/{FORWARDS.get(route, route)}"):
            found.append(f"ended up at {path}")
        panels = page.locator(PAGE_ERROR)
        if panels.count():
            title = panels.first.locator("xpath=../..").locator("h3").first
            found.append(f"error panel: {title.inner_text().strip() if title.count() else '?'}")
        found += [f"JS error: {e}" for e in current["js"]]
        found += [f"backend {r}" for r in dict.fromkeys(current["http"])]
        return found

    first_pass = {label: route for label, route in SCHOOL_ADMIN_ROUTES.items() if check(route, SETTLE_MS)}

    problems: list[str] = []
    known: list[str] = []
    for label, route in first_pass.items():
        found = check(route, RECHECK_SETTLE_MS)
        if not found:
            continue
        line = f"{label} (/module/{route}): " + "; ".join(found)
        if route in KNOWN_ISSUES:
            known.append(f"{line}\n      known issue: {KNOWN_ISSUES[route]}")
        else:
            problems.append(line)

    print(f"\nSchoolAdmin sweep: {len(SCHOOL_ADMIN_ROUTES)} pages, "
          f"{len(first_pass)} reopened after a first-pass failure, "
          f"{len(known)} known issues, {len(problems)} new problems")
    for line in known:
        print(f"  {line}")
    assert not problems, (
        f"{len(problems)} of {len(SCHOOL_ADMIN_ROUTES)} SchoolAdmin pages had problems "
        f"(each failed twice):\n  " + "\n  ".join(problems)
    )
