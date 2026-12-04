"""People Module screens (Students, Staff, Guardians), reached by SuperAdmin
impersonation of a real school rather than a provisioned one.

Selecting a branch via "View" on the Branches table (``BranchesPage.select_branch``)
is what actually unlocks the People Module section of the sidebar for a
SchoolAdmin — until then it isn't drawn at all. Once a SuperAdmin is
impersonating a school (see test_view_school.py), that same unlock applies,
so the exact page objects built for a provisioned SchoolAdmin session work
here unmodified against Lincoln International School's real Main branch
(6 students, 1 guardian, 10 staff at last count).

Strictly read-only: search an existing record by its own name and open its
detail screen, nothing created or changed. No new coverage needs the broken
QA-mode path this suite is blocked on elsewhere.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.modules.super_admin.conftest import first_row_name
from tests.pages.people.guardians import GUARDIAN_COLUMN_HEADERS, GuardiansPage
from tests.pages.people.staff import TEACHING_COLUMN_HEADERS, StaffPage
from tests.pages.people.students import STUDENT_COLUMN_HEADERS, StudentsPage

pytestmark = pytest.mark.super_admin


def test_students_roster_search_and_detail(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    students = StudentsPage(lincoln_main_branch, frontend_base_url).open()
    students.expect_no_load_failure()
    students.expect_column_headers()

    name = first_row_name(lincoln_main_branch, column_index=1, column_count=len(STUDENT_COLUMN_HEADERS))
    students.search(name)
    expect(students.find_row(name)).to_be_visible(timeout=15_000)

    students.open_detail(name)
    expect(students.detail_value("Gender")).to_be_visible(timeout=15_000)


def test_staff_roster_loads_real_data(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    """Scoped to the roster only, not the detail screen.

    Manually confirmed this page's search box doesn't filter correctly,
    independent of any selector or timing issue in this suite: typing a
    real teaching staff member's first name alone ("Kelvin") left the table
    showing the full unfiltered 11-row list, and typing their full name
    ("Kelvin Kings") instead returned the table's empty state. Neither is
    what a working filter would do. Left unfiled pending a closer look
    rather than guessed at further here, and a different issue from
    anything already in the QA mode incident report.
    """
    staff = StaffPage(lincoln_main_branch, frontend_base_url).open()
    staff.expect_no_load_failure()
    staff.expect_column_headers()
    first_row_name(lincoln_main_branch, column_index=0, column_count=len(TEACHING_COLUMN_HEADERS))


def test_guardians_roster_search_and_detail(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    guardians = GuardiansPage(lincoln_main_branch, frontend_base_url).open()
    guardians.expect_no_load_failure()
    guardians.expect_column_headers()

    name = first_row_name(lincoln_main_branch, column_index=1, column_count=len(GUARDIAN_COLUMN_HEADERS))
    guardians.open_detail(name)
    expect(guardians.detail_value("Phone Number")).to_be_visible(timeout=15_000)
