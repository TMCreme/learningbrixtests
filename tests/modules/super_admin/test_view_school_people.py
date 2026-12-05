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
    staff = StaffPage(lincoln_main_branch, frontend_base_url).open()
    staff.expect_no_load_failure()
    staff.expect_column_headers()
    first_row_name(lincoln_main_branch, column_index=0, column_count=len(TEACHING_COLUMN_HEADERS))


def test_staff_search_by_first_name_and_full_name(
    lincoln_main_branch: Page, frontend_base_url: str
) -> None:
    """Search narrows by a first name alone, and finds the same person by full name.

    Both used to fail: a first name left the whole roster showing (out-of-order
    replies per keystroke), and a full name showed the empty state (the API
    matches first and other names separately). Fixed in smsfrontend 16025a61.
    """
    staff = StaffPage(lincoln_main_branch, frontend_base_url).open()
    staff.expect_no_load_failure()
    rows = lincoln_main_branch.locator("table tbody tr")
    expect(rows.first.get_by_role("cell")).to_have_count(len(TEACHING_COLUMN_HEADERS), timeout=20_000)

    names = _first_cell_names(rows)
    full_name = next((n for n in names if len(n.split()) > 1), None)
    if full_name is None:
        pytest.skip("No teaching staff member with a multi-word name to search for.")
    first_word = full_name.split()[0]
    others = [n for n in names if first_word.lower() not in n.lower()]
    assert others, "Every staff member shares the first name, so narrowing can't be checked."

    for term in (first_word, full_name):
        expect(staff.find_row(term)).to_be_visible(timeout=15_000)
        expect(rows.filter(has_text=full_name).first).to_be_visible(timeout=15_000)
        for other in others:
            expect(rows.filter(has_text=other)).to_have_count(0, timeout=15_000)


def _first_cell_names(rows) -> list[str]:
    """The name line of each row's first cell (below its initials badge)."""
    names = []
    for i in range(rows.count()):
        lines = [l.strip() for l in rows.nth(i).get_by_role("cell").first.inner_text().splitlines() if l.strip()]
        # The cell stacks initials, full name, then "ID: ..." — keep the name.
        named = [l for l in lines if not l.startswith("ID:") and len(l) > 2]
        if named:
            names.append(named[0])
    return names


def test_guardians_roster_search_and_detail(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    guardians = GuardiansPage(lincoln_main_branch, frontend_base_url).open()
    guardians.expect_no_load_failure()
    guardians.expect_column_headers()

    name = first_row_name(lincoln_main_branch, column_index=1, column_count=len(GUARDIAN_COLUMN_HEADERS))
    guardians.open_detail(name)
    expect(guardians.detail_value("Phone Number")).to_be_visible(timeout=15_000)
