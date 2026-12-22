"""Student: request a book from the catalogue on screen.

The Library Admin account adds a "QA Test" book with one copy over the API, the
student finds it in /module/catalogue and sends a "Request Book" from the row
menu, and the request is read back from the student's own request list. The
Librarian test (tests/modules/librarian/test_librarian_borrowing.py) covers what
happens to a request after that.

Cleanup (before and after) deletes the student's requests for QA books and the
QA books themselves.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, _items
from tests.modules.librarian.test_librarian_borrowing import BRANCH_ID, CATEGORY, _purge_qa_loans
from tests.pages.library.catalogue import CataloguePage

pytestmark = pytest.mark.student


@pytest.fixture
def qa_book_for_student(backend_api: BackendAPI, settings: Settings) -> Iterator[tuple[dict, int, str]]:
    if not (settings.librarian_email and settings.student_email):
        pytest.skip("LIBRARIAN_EMAIL and STUDENT_EMAIL are needed")
    librarian_token = backend_api.login(settings.librarian_email, settings.librarian_password)["access_token"]
    student_login = backend_api.login(settings.student_email, settings.student_password)
    student_id = int(student_login["id"])
    _purge_qa_loans(backend_api, librarian_token, student_id)

    categories = _items(backend_api.get("/book/categories/", token=librarian_token).json())
    category_id = next(c["id"] for c in categories if str(c.get("name")).strip() == CATEGORY)
    created = backend_api.post("/books/create/", token=librarian_token, json={
        "title": f"{QA_PREFIX} Student Book {uuid.uuid4().hex[:6]}",
        "isbn": f"978{uuid.uuid4().int % 10**10:010d}",
        "publisher": "QA Press", "description": "Requested by the QA suite.",
        "published_date": "2020-05-04", "number_of_pages": 100, "category_id": category_id,
        "author_names": ["QA Author"], "school_branch_id": BRANCH_ID,
    })
    assert created.status_code < 400, created.text[:300]
    book = created.json()
    added = backend_api.post(f"/book/copies/books/{book['id']}/add-copies", token=librarian_token,
                             json={"num_copies": 1, "physical_location": "QA Shelf",
                                   "physical_condition": "new"})
    assert added.status_code < 400, added.text[:300]
    yield book, student_id, student_login["access_token"]
    _purge_qa_loans(backend_api, librarian_token, student_id)


def test_student_requests_a_book_from_the_catalogue(
    student_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    qa_book_for_student: tuple[dict, int, str],
) -> None:
    book, student_id, student_token = qa_book_for_student
    catalogue = CataloguePage(student_page, frontend_base_url)
    catalogue.open().wait_for_table()
    catalogue.expect_no_load_failure()
    catalogue.search(book["title"])
    row = catalogue.row(book["title"])
    expect(row).to_be_visible(timeout=30_000)

    row.locator("button").last.click()
    student_page.get_by_role("menuitem", name=re.compile(r"Request Book", re.I)).click()
    dialog = student_page.get_by_role("dialog").filter(has_text="Request Book")
    expect(dialog).to_be_visible(timeout=15_000)
    expect(dialog.locator("input").first).to_have_value(book["title"])
    dialog.get_by_role("button", name=re.compile(r"^\s*Send Request\s*$", re.I)).click()
    catalogue.expect_toast(re.compile(r"Book successfully requested", re.I), timeout_ms=30_000)
    expect(dialog).to_be_hidden(timeout=15_000)

    mine = _items(backend_api.get(f"/book-requests/student/{student_id}", token=student_token,
                                  timeout=90).json())
    requests = [r for r in mine if (r.get("book") or {}).get("id") == book["id"] or r.get("book_id") == book["id"]]
    assert len(requests) == 1, mine
    assert requests[0]["status"] == "pending", requests[0]
