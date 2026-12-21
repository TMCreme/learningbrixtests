"""A real Library Admin catalogues a book, shelves copies, edits it, deletes it.

Runs on Lincoln International School, Main branch. The book is named
"QA Test …", filed under the existing "Other" category, and deleted at the end;
a backend sweep before and after the test removes any left behind by a failed run.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.library.manage_books import ManageBooksPage

pytestmark = pytest.mark.librarian

CATEGORY = "Other"


@pytest.fixture
def book_cleanup(backend_api: BackendAPI, librarian: Credentials) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(librarian.email, librarian.password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/books/",
                         delete_path="/books/{id}/delete/", name_keys=("title",),
                         params={"search": QA_PREFIX})
    sweep()
    yield
    sweep()


def test_librarian_catalogues_edits_and_deletes_a_book(
    librarian_page: Page, frontend_base_url: str, book_cleanup: None
) -> None:
    tag = uuid.uuid4().hex[:6]
    title = f"{QA_PREFIX} Book {tag}"
    retitled = f"{QA_PREFIX} Book {tag} Revised"
    isbn = f"978{uuid.uuid4().int % 10**10:010d}"

    books = ManageBooksPage(librarian_page, frontend_base_url).open().wait_for_register()
    books.expect_manage_view()
    books.expect_authoring_controls()
    books.expect_no_load_failure()

    # Create
    books.add_book(title=title, isbn=isbn, authors="QA Author", publisher="QA Press",
                   category=CATEGORY, published_date="2020-05-04", pages=120,
                   description="Catalogued by the QA suite.")
    books.search(tag)
    books.expect_total(1)
    books.expect_book(title, author="QA Author", isbn=isbn, category=CATEGORY, copies=0)

    # Shelve copies
    books.add_copies(title, copies=2, location="QA Shelf", condition="New")
    books.expect_book(title, copies=2, total_copies=2)

    # Edit
    books.edit_book(title, new_title=retitled, category=CATEGORY,
                    description="Revised by the QA suite.", pages=130)
    books.expect_book(retitled, category=CATEGORY)

    # Delete
    books.delete_book(retitled)
    books.expect_no_load_failure()
