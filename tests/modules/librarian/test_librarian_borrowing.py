"""A real Library Admin works the borrowing desk end to end.

The test Student's side (asking to borrow, renew and return) goes through the
API, the way the student pages send it; every Library Admin decision is made in
the Returns & Renewals screen:

1. the Student asks for a QA book and the Library Admin rejects it;
2. the Student asks again and the Library Admin approves it, handing over a copy;
3. the Student asks to renew and the Library Admin approves the renewal;
4. the Student asks to return it and the Library Admin takes it back.

Runs on Lincoln International School, Main branch. Everything is tied to one
"QA Test …" book. Cleanup (before and after) deletes that book's return/renewal
requests, then its book requests, then the book, so no loan history is left.

The delete routes are /…/{id}/delete/ (see the backend's /docs). The desk's own
Delete item calls /book-requests/{id}/ instead, which redirects to a 405, so
deleting a request from the screen fails (frontend bug, found Dec 20, 2026).
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, _items
from tests.pages.library.requests_and_renewals_admin import (
    TAB_BOOK_REQUESTS,
    TAB_RETURNS_RENEWALS,
    RequestDeskPage,
)

pytestmark = pytest.mark.librarian

BRANCH_ID = 38  # Lincoln, Main
CATEGORY = "Other"


def _is_qa(title: object) -> bool:
    return str(title or "").lower().startswith(QA_PREFIX.lower())


def _purge_qa_loans(api: BackendAPI, token: str, student_id: int) -> None:
    """Delete the Student's return/renewal and book requests for QA books, then the QA books.

    Read through the per-student routes: the branch-wide lists are slow enough
    to time out on Heroku.
    """
    for path, delete in ((f"/return-renewal-requests/user/{student_id}", "/return-renewal-requests/{id}/delete/"),
                         (f"/book-requests/student/{student_id}", "/book-requests/{id}/delete/")):
        try:
            response = api.get(path, token=token, timeout=90)
        except Exception:  # noqa: BLE001 - cleanup must not hide the test result
            continue
        if response.status_code == 200:
            for row in _items(response.json()):
                if _is_qa((row.get("book") or {}).get("title")):
                    _safe_delete(api, token, delete.format(id=row["id"]))
    books = api.get("/books/", token=token, params={"search": QA_PREFIX, "limit": 100})
    if books.status_code == 200:
        for book in _items(books.json()):
            if _is_qa(book.get("title")):
                _safe_delete(api, token, f"/books/{book['id']}/delete/")


def _safe_delete(api: BackendAPI, token: str, path: str) -> None:
    try:
        api.delete(path, token=token)
    except Exception:  # noqa: BLE001 - cleanup must not hide the test result
        pass


def _make_qa_book(backend_api: BackendAPI, librarian_token: str) -> dict:
    """A QA book with one copy; _purge_qa_loans deletes it."""
    categories = _items(backend_api.get("/book/categories/", token=librarian_token).json())
    category_id = next(c["id"] for c in categories if str(c.get("name")).strip() == CATEGORY)
    tag = uuid.uuid4().hex[:6]
    created = backend_api.post("/books/create/", token=librarian_token, json={
        "title": f"{QA_PREFIX} Loan Book {tag}",
        "isbn": f"978{uuid.uuid4().int % 10**10:010d}",
        "publisher": "QA Press",
        "description": "Lent and returned by the QA suite.",
        "published_date": "2020-05-04",
        "number_of_pages": 100,
        "category_id": category_id,
        "author_names": ["QA Author"],
        "school_branch_id": BRANCH_ID,
    })
    assert created.status_code < 400, created.text[:300]
    book = created.json()
    added = backend_api.post(f"/book/copies/books/{book['id']}/add-copies", token=librarian_token,
                             json={"num_copies": 1, "physical_location": "QA Shelf",
                                   "physical_condition": "new"})
    assert added.status_code < 400, added.text[:300]
    return backend_api.get(f"/books/{book['id']}", token=librarian_token).json()


@pytest.fixture
def librarian_token(backend_api: BackendAPI, librarian: Credentials) -> str:
    return backend_api.login(librarian.email, librarian.password)["access_token"]


@pytest.fixture
def student_session(backend_api: BackendAPI, settings) -> tuple[str, int]:
    if not settings.student_email:
        pytest.skip("STUDENT_EMAIL is not set")
    login = backend_api.login(settings.student_email, settings.student_password)
    return login["access_token"], int(login["id"])


@pytest.fixture
def qa_book(backend_api: BackendAPI, librarian_token: str,
            student_session: tuple[str, int]) -> Iterator[dict]:
    student_id = student_session[1]
    _purge_qa_loans(backend_api, librarian_token, student_id)
    yield _make_qa_book(backend_api, librarian_token)
    _purge_qa_loans(backend_api, librarian_token, student_id)


def _ask_to_borrow(api: BackendAPI, student: tuple[str, int], book: dict) -> int:
    token, user_id = student
    response = api.post("/book-requests/create/", token=token,
                        json={"request_type": "instant", "book_id": book["id"], "user_id": user_id})
    assert response.status_code < 400, response.text[:300]
    return int(response.json()["id"])


def _ask(api: BackendAPI, student: tuple[str, int], book: dict, *, request_id: int,
         copy_id: int, kind: str) -> int:
    token, user_id = student
    response = api.post("/return-renewal-requests/create/", token=token, json={
        "request_type": kind, "comment": f"QA {kind} request", "book_request_id": request_id,
        "book_copy_id": copy_id, "book_id": book["id"], "user_id": user_id,
    })
    assert response.status_code < 400, response.text[:300]
    return int(response.json()["id"])


def _request(api: BackendAPI, student: tuple[str, int], request_id: int) -> dict:
    """One of the Student's own requests (the branch-wide list is too slow to read)."""
    token, user_id = student
    rows = _items(api.get(f"/book-requests/student/{user_id}", token=token).json())
    return next(r for r in rows if r["id"] == request_id)


def test_librarian_rejects_approves_renews_and_takes_back_a_loan(
    librarian_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    librarian_token: str, student_session: tuple[str, int], qa_book: dict,
) -> None:
    title = qa_book["title"]
    copy = qa_book["available_copies_list"][0]
    desk = RequestDeskPage(librarian_page, frontend_base_url)

    # 1. Reject
    first = _ask_to_borrow(backend_api, student_session, qa_book)
    desk.open().wait_for_table()
    desk.open_tab(TAB_BOOK_REQUESTS)
    desk.reject_request(title, reason="QA: rejected on purpose.")
    assert _request(backend_api, student_session, first)["status"] == "rejected"

    # 2. Approve, handing over the copy
    second = _ask_to_borrow(backend_api, student_session, qa_book)
    desk.open().wait_for_table()
    desk.open_tab(TAB_BOOK_REQUESTS)
    due = (date.today() + timedelta(days=14)).isoformat()
    desk.approve_request(title, copy_name=copy["name"], expected_return_date=due)
    lent = _request(backend_api, student_session, second)
    assert lent["status"] == "approved", lent

    # 3. Renew
    _ask(backend_api, student_session, qa_book, request_id=second, copy_id=copy["id"], kind="renewal")
    desk.open().wait_for_table()
    desk.open_tab(TAB_RETURNS_RENEWALS)
    desk.approve_renewal(title, new_return_date=(date.today() + timedelta(days=21)).isoformat())

    # 4. Return
    _ask(backend_api, student_session, qa_book, request_id=second, copy_id=copy["id"], kind="return")
    desk.open().wait_for_table()
    desk.open_tab(TAB_RETURNS_RENEWALS)
    desk.approve_return(title, condition="Good Condition", comment="QA: returned in good condition.")

    book = backend_api.get(f"/books/{qa_book['id']}", token=librarian_token).json()
    assert int(book.get("available_copies_count") or 0) == 1, (
        f"After the return the copy should be back on the shelf: {book.get('available_copies_count')}"
    )


def _desk_delete(desk: RequestDeskPage, page: Page, title: str) -> None:
    """Row menu → Delete → "Yes, Delete" on the confirm, then the success toast."""
    import re

    from playwright.sync_api import expect

    desk.open_row_menu(title)
    page.get_by_role("menuitem", name=re.compile(r"^\s*Delete\s*$")).first.click()
    page.locator(".ant-modal-confirm").get_by_role("button", name=re.compile(r"Yes, Delete")).click()
    desk.expect_toast(re.compile(r"Deleted successfully", re.I), timeout_ms=30_000)


@pytest.fixture
def second_qa_book(backend_api: BackendAPI, librarian_token: str, qa_book: dict) -> dict:
    """Made after qa_book's opening purge; qa_book's closing purge deletes it too."""
    return _make_qa_book(backend_api, librarian_token)


def test_librarian_deletes_requests_from_the_desk(
    librarian_page: Page, frontend_base_url: str, backend_api: BackendAPI, librarian_token: str,
    student_session: tuple[str, int], qa_book: dict, second_qa_book: dict,
) -> None:
    """The desk's Delete, on both tabs. It used to call /book-requests/{id}/ and
    /return-renewal-requests/{id}/, which redirect to a 405; the routes are
    .../{id}/delete/ (fixed Dec 21, 2026).

    Each delete is the last thing done to its book: after either delete the
    backend still treats the request as pending and refuses the next one for
    that book (see the xfails below). The lent copy is cleaned up with its book."""
    token, user_id = student_session
    desk = RequestDeskPage(librarian_page, frontend_base_url)

    # 1. Book Requests tab: a pending request on the first book
    pending = _ask_to_borrow(backend_api, student_session, qa_book)
    desk.open().wait_for_table()
    desk.open_tab(TAB_BOOK_REQUESTS)
    _desk_delete(desk, librarian_page, qa_book["title"])
    desk.expect_request_absent(qa_book["title"])
    gone = backend_api.get(f"/book-requests/{pending}", token=librarian_token)
    assert gone.status_code == 404, f"the deleted book request is still stored: {gone.status_code} {gone.text[:200]}"

    # 2. Returns / Renewals tab: lend the second book, then delete its pending renewal
    title = second_qa_book["title"]
    copy = second_qa_book["available_copies_list"][0]
    lent = _ask_to_borrow(backend_api, student_session, second_qa_book)
    desk.open().wait_for_table()
    desk.open_tab(TAB_BOOK_REQUESTS)
    desk.approve_request(title, copy_name=copy["name"],
                         expected_return_date=(date.today() + timedelta(days=14)).isoformat())
    _ask(backend_api, student_session, second_qa_book, request_id=lent, copy_id=copy["id"], kind="renewal")
    desk.open().wait_for_table()
    desk.open_tab(TAB_RETURNS_RENEWALS)
    _desk_delete(desk, librarian_page, title)
    desk.expect_request_absent(title)
    renewals = _items(backend_api.get(f"/return-renewal-requests/user/{user_id}", token=token, timeout=90).json())
    assert not [r for r in renewals if (r.get("book") or {}).get("title") == title], (
        "the deleted renewal request is still stored")


@pytest.mark.xfail(
    strict=True,
    reason="Backend (Dec 22, 2026): after a pending book request is deleted (204, then GET gives 404), "
    "POST /book-requests/create/ for the same book still answers 400 'The request for this book is pending'.",
)
def test_student_can_ask_again_after_a_request_is_deleted(
    backend_api: BackendAPI, librarian_token: str, student_session: tuple[str, int], qa_book: dict,
) -> None:
    first = _ask_to_borrow(backend_api, student_session, qa_book)
    deleted = backend_api.delete(f"/book-requests/{first}/delete/", token=librarian_token)
    assert deleted.status_code == 204, deleted.text
    _ask_to_borrow(backend_api, student_session, qa_book)


@pytest.mark.xfail(
    strict=True,
    reason="Backend (Dec 22, 2026): after a pending renewal is deleted (204, gone from the student's list), "
    "a return request for the same loan answers 400 'A return renewal request is already pending.'",
)
def test_student_can_return_after_a_renewal_is_deleted(
    backend_api: BackendAPI, librarian: Credentials, student_session: tuple[str, int], qa_book: dict,
) -> None:
    login = backend_api.login(librarian.email, librarian.password)
    librarian_token, librarian_id = login["access_token"], int(login["id"])
    copy = qa_book["available_copies_list"][0]
    lent = _ask_to_borrow(backend_api, student_session, qa_book)
    approved = backend_api.put(f"/book-requests/{lent}/approve/", token=librarian_token, json={
        "book_copy_id": copy["id"], "managed_by": librarian_id,
        "checkout_date": f"{date.today().isoformat()}T09:00:00",
        "expected_return_date": f"{(date.today() + timedelta(days=14)).isoformat()}T09:00:00"})
    assert approved.status_code < 300, approved.text[:300]
    renewal = _ask(backend_api, student_session, qa_book, request_id=lent, copy_id=copy["id"], kind="renewal")
    deleted = backend_api.delete(f"/return-renewal-requests/{renewal}/delete/", token=librarian_token)
    assert deleted.status_code == 204, deleted.text
    _ask(backend_api, student_session, qa_book, request_id=lent, copy_id=copy["id"], kind="return")
