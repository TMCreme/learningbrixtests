"""Account → Fee Management (/module/fees), via SuperAdmin impersonation.

Read-only: reads the real fee ledger already on Lincoln International
School's Main branch (GHC 39,700 total fees at last check) rather than
creating or changing a charge.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.modules.super_admin.conftest import first_row_name
from tests.pages.account.fees import FeesPage

pytestmark = pytest.mark.super_admin

# checkbox, row-expand chevron, Student, Class, Total Fees, Discount, Net Fee,
# Arrears, Balance, Last Payment — see the FeeManagement table's own
# <TableHead> order.
FEES_COLUMN_COUNT = 10
STUDENT_COLUMN_INDEX = 2


def test_ledger_loads_with_real_stats_and_student(
    lincoln_main_branch: Page, frontend_base_url: str
) -> None:
    fees = FeesPage(lincoln_main_branch, frontend_base_url).open()
    fees.expect_loaded()
    fees.expect_no_load_failure()
    fees.expect_stats()
    fees.expect_ledger()
    fees.expect_filters()

    name = first_row_name(
        lincoln_main_branch, column_index=STUDENT_COLUMN_INDEX, column_count=FEES_COLUMN_COUNT
    )
    expect(fees.find_student_row(name)).to_be_visible(timeout=15_000)
