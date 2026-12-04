"""Library → Catalogue (/module/catalogue), via SuperAdmin impersonation.

Read-only: searches the real 732-book catalogue already on Lincoln
International School rather than creating anything. A SuperAdmin lands on
the reader-facing "Library Books" view here, not the librarian's "Manage
Books" register — CataloguePage's own ``expect_reader_view`` already encodes
that as the expected shape for any non-SchoolAdmin role, so this asserts the
behaviour actually observed rather than assuming admin capabilities.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.pages.library.catalogue import CataloguePage

pytestmark = pytest.mark.super_admin


def test_search_filters_to_matching_book(lincoln_main_branch: Page, frontend_base_url: str) -> None:
    catalogue = CataloguePage(lincoln_main_branch, frontend_base_url).open()
    catalogue.wait_for_table()
    catalogue.expect_reader_view()
    catalogue.expect_column_headers()

    first_row = catalogue.rows().first
    expect(first_row).to_be_visible(timeout=20_000)
    # Column 0 is the unlabelled thumbnail cell (an image, no text) — Title is 1.
    title = first_row.locator("td").nth(1).inner_text().strip()
    assert title, "First book row's title cell was empty"

    catalogue.search(title)
    expect(catalogue.row(title)).to_be_visible(timeout=15_000)
