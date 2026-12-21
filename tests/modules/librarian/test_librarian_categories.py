"""A real Library Admin adds a book category, edits it, and deletes it.

Runs on Lincoln International School, Main branch. The category is named
"QA Test …" and deleted at the end; a backend sweep before and after the test
removes any left behind by a failed run.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.library.categories import ADD_CATEGORY_TRIGGER, RENDERED_DATE, CategoriesPage

pytestmark = pytest.mark.librarian


@pytest.fixture
def category_cleanup(backend_api: BackendAPI, librarian: Credentials) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(librarian.email, librarian.password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/book/categories/",
                         delete_path="/book/categories/{id}/delete/", name_keys=("name",))
    sweep()
    yield
    sweep()


def test_librarian_creates_edits_and_deletes_a_book_category(
    librarian_page: Page, frontend_base_url: str, category_cleanup: None
) -> None:
    tag = uuid.uuid4().hex[:6]
    name = f"{QA_PREFIX} Category {tag}"
    renamed = f"{QA_PREFIX} Category {tag} Renamed"

    categories = CategoriesPage(librarian_page, frontend_base_url).open()
    categories.expect_no_load_failure()
    expect(categories.count_badge()).to_be_visible(timeout=20_000)

    add = librarian_page.get_by_role("button", name=ADD_CATEGORY_TRIGGER)
    try:
        expect(add.first).to_be_visible(timeout=10_000)
    except AssertionError:
        raise AssertionError(
            "A Library Admin (manage_categories) gets no Add Category button or row menu. "
            "Known frontend bug (Dec 20, 2026): categories/page.tsx line 67 checks "
            'usePermission("guardians", ...) instead of "categories", so only roles that '
            "manage guardians can manage book categories."
        ) from None

    # Create
    categories.create_category(name=name, description="Shelf added by the QA suite.")
    categories.search("")
    expect(categories.cell(name, "description")).to_have_text("Shelf added by the QA suite.")
    expect(categories.cell(name, "date_added")).to_have_text(RENDERED_DATE)

    # Edit
    categories.edit_category(name=name, new_name=renamed, description="Renamed by the QA suite.")
    expect(categories.cell(renamed, "description")).to_have_text("Renamed by the QA suite.")
    categories.expect_no_load_failure()

    # Delete
    categories.delete_category(name=renamed)
    expect(categories.find_row(renamed)).to_have_count(0)
    categories.expect_no_load_failure()
