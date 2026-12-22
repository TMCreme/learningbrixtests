"""Teacher: see their own change request on "My Change Requests", then withdraw it.

Nothing a teacher can open authors a change request (the only "Request Change"
buttons are on fee and income pages a teacher can't reach), so the request is
filed over the API as the teacher, the same way the provisioned-school test in
tests/modules/change_requests does. It is an Income create, which is what the
workflow supports.

Lincoln rule: change requests may only be filed if they can be withdrawn. This
one is withdrawn on screen right away (the bin on a pending row), and cleanup
(before and after) withdraws any "QA Test" request still pending.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, _items
from tests.pages.change_requests.change_request import ChangeRequestsPage

pytestmark = pytest.mark.teacher

BRANCH_ID = 38  # Lincoln Main


def _withdraw_qa(api: BackendAPI, token: str) -> None:
    mine = _items(api.get("/pending-changes/my-requests", token=token,
                          params={"skip": 0, "limit": 100}).json())
    for request in mine:
        if str(request.get("change_summary", "")).startswith(QA_PREFIX) and request.get("status") == "pending":
            api.delete(f"/pending-changes/{request['id']}", token=token)


def file_qa_request(api: BackendAPI, token: str) -> dict:
    _withdraw_qa(api, token)
    response = api.post("/pending-changes/request", token=token, json={
        "model_name": "Income", "module_name": "incomes_and_expenses", "action": "create",
        "record_id": None,
        "new_values": {"amount": 1, "description": f"{QA_PREFIX} withdrawn by the test",
                       "income_type_id": 1, "school_branch_id": BRANCH_ID},
        "change_summary": f"{QA_PREFIX} change request {uuid.uuid4().hex[:6]}",
        "branch_id": BRANCH_ID,
    })
    assert response.status_code < 300, response.text
    return response.json()


def view_and_withdraw(browser_page: Page, frontend_base_url: str, api: BackendAPI,
                      token: str, request: dict) -> None:
    """Find the request on My Change Requests, read its details, withdraw it."""
    request_id = int(request["id"])
    page = ChangeRequestsPage(browser_page, frontend_base_url)
    page.open().wait_for_table()
    page.expect_no_load_failure()

    # The list no longer shows the "#id" column ChangeRequestsPage.row() keys
    # on, so the row is found by content; that's only unambiguous while the
    # user has no other pending Income request.
    others = [r for r in _items(api.get("/pending-changes/my-requests", token=token,
                                        params={"skip": 0, "limit": 100}).json())
              if r["id"] != request_id and r.get("status") == "pending" and r.get("model_name") == "Income"]
    if others:
        pytest.skip("Other pending Income requests exist; the QA row can't be told apart.")
    row = page.rows().filter(has_text="Income").filter(has_text=re.compile(r"Pending", re.I))
    expect(row).to_have_count(1, timeout=25_000)
    buttons = row.locator("td").last.get_by_role("button")
    expect(buttons).to_have_count(2)  # view + withdraw (only offered while pending)

    buttons.first.click()
    expect(browser_page.get_by_role("dialog")).to_contain_text(request["change_summary"])
    page.close_details()

    # The bin asks first; Cancel keeps the request.
    buttons.last.click()
    confirm = browser_page.get_by_role("dialog").filter(has_text="Withdraw this request?")
    expect(confirm).to_be_visible(timeout=10_000)
    confirm.get_by_role("button", name=re.compile(r"^\s*Cancel\s*$", re.I)).click()
    expect(confirm).to_be_hidden(timeout=10_000)
    expect(row).to_have_count(1)

    buttons.last.click()
    expect(confirm).to_be_visible(timeout=10_000)
    confirm.get_by_role("button", name=re.compile(r"^\s*Withdraw\s*$", re.I)).click()
    page.expect_toast(re.compile(r"Request deleted successfully", re.I), timeout_ms=20_000)
    expect(row).to_have_count(0, timeout=20_000)

    mine = _items(api.get("/pending-changes/my-requests", token=token,
                          params={"skip": 0, "limit": 100}).json())
    assert all(r["id"] != request_id for r in mine), "the withdrawn request is still stored"


@pytest.fixture
def qa_change_request(backend_api: BackendAPI, teacher_token: str) -> Iterator[dict]:
    yield file_qa_request(backend_api, teacher_token)
    _withdraw_qa(backend_api, teacher_token)


def test_teacher_views_and_withdraws_change_request(
    teacher_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    teacher_token: str, qa_change_request: dict,
) -> None:
    # No expect_approver_queue_absent(): Lincoln's Teacher role holds manage
    # change_requests (GET /pending-changes/ answers 200), so the
    # "Pending Requests" link is rightly shown for this teacher.
    view_and_withdraw(teacher_page, frontend_base_url, backend_api, teacher_token, qa_change_request)
