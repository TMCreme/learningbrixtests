"""Payroll → Employee Benefits (/module/employee_benefit), via SuperAdmin
impersonation.

Unlike Branches (test_view_school.py), this entity has **no delete control
anywhere in the UI** — checked both the row's "···" menu (View/Edit only) and
the detail screen's own Actions panel. That makes "create" fundamentally
different here: a Branch round-trips to a clean slate, but an Employee
Benefit, once created, is permanently attached to whichever real employee it
was assigned to. Writing a repeatable automated *create* test for this would
mean every run permanently attaches a benefit to a different real person on
Lincoln International School, with no way to undo it — unacceptable data
growth on a real, shared backend.

So this file does not create a new benefit. Instead, it exercises the one
benefit already created manually this session (for John Nartey, a Headmaster
who had none before), tagged via its own Tax Exemptions field with
"TEST QA PROBE - SAFE TO DELETE" so the record identifies itself wherever
it's seen. The edit test re-applies the same values every run, which is
idempotent — it updates the one tagged row rather than creating a new one.

If a UI delete control is ever added to this screen, this file should grow a
proper create-and-delete test to match test_view_school.py's pattern instead.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.pages.payroll.employee_benefit import EmployeeBenefitsPage

pytestmark = pytest.mark.super_admin

TEST_TAG = "TEST QA PROBE - SAFE TO DELETE"
# The register renders this employee's name as "John  Nartey" — a genuine
# double space in the real data (first_name/other_names concatenation), not a
# typo here. The page object's own docstring says to prefer an email for
# exactly this reason, so that's what identifies the row; the display name is
# only ever matched with a whitespace-tolerant pattern.
MARKED_EMPLOYEE_EMAIL = "john.nartey@email.com"


def test_marked_test_record_is_readable(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    """The manually-created, self-tagged test record is visible and intact."""
    benefits = EmployeeBenefitsPage(lincoln_main_branch, frontend_base_url).open()
    benefits.expect_no_load_failure()
    benefits.expect_column_headers()
    benefits.expect_register()

    row = benefits.expect_row(MARKED_EMPLOYEE_EMAIL)
    expect(row).to_contain_text("Junior Staff Band")
    expect(row).to_contain_text("50.00")


def test_edit_is_idempotent(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    """Re-applying the same edit updates the one tagged row, not a new one."""
    benefits = EmployeeBenefitsPage(lincoln_main_branch, frontend_base_url).open()
    benefits.expect_register()
    form = benefits.open_edit_form(MARKED_EMPLOYEE_EMAIL)

    form.set_tax_relief("50")
    form.set_tax_exemption(TEST_TAG)
    form.submit_update()

    row = benefits.expect_row(MARKED_EMPLOYEE_EMAIL)
    expect(row).to_contain_text("50.00")
    # Still exactly one row for this employee — the edit updated it in place.
    expect(benefits.row(MARKED_EMPLOYEE_EMAIL)).to_have_count(1)
