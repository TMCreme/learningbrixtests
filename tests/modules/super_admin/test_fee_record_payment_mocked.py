"""Manual "Record Payment" (cash / mobile money), with the save mocked out.

Same screen as test_fee_payments_mocked.py: SuperAdmin "View School" of
Lincoln's Main branch → Fee Management → a student's Record Payment dialog.

Lincoln's fees are real, so nothing is saved: every POST to /fee-payment/
(the standard fee endpoint and the arrears one) is answered in the browser and
never reaches the backend. ExpressPayMock stays installed too, so no payments
call can get out either. These tests check what the dialog *sends* for each
payment method, and what it does with a success and with a refusal. Whether
the backend records the payment and updates balances is not exercised.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, Route, expect

from tests.fixtures.payment_mock import ExpressPayMock
from tests.modules.super_admin.test_fee_payments_mocked import ROWS_TO_TRY
from tests.pages.account.fee_payment import RecordPaymentDialog, open_record_payment
from tests.pages.account.fees import FeesPage

pytestmark = [pytest.mark.super_admin, pytest.mark.school_admin]

FEE_PAYMENT_POST = re.compile(r"/api/v\d+/fee-payment/(\?|arrears/\d+/pay)")


class SaveMock:
    """Answers the dialog's save in the browser and records what it sent."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.sent: list[dict] = []
        self.failure: tuple[int, str] | None = None

    def install(self) -> "SaveMock":
        self.page.context.route(FEE_PAYMENT_POST, self._handle)
        return self

    def _handle(self, route: Route) -> None:
        request = route.request
        cors = {"Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                "Access-Control-Allow-Credentials": "true",
                "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}
        if request.method == "OPTIONS":
            return route.fulfill(status=204, headers=cors)
        if request.method != "POST":
            return route.fallback()
        self.sent.append({"url": request.url, "body": request.post_data_json or {},
                          "idempotency_key": request.headers.get("idempotency-key")})
        if self.failure:
            code, detail = self.failure
            return route.fulfill(status=code, headers=cors, content_type="application/json",
                                 body=json.dumps({"detail": detail}))
        return route.fulfill(status=201, headers=cors, content_type="application/json",
                             body=json.dumps({"id": 0, "message": "mocked"}))


@pytest.fixture
def save_mock(lincoln_main_branch: Page, frontend_base_url: str) -> Iterator[SaveMock]:
    payments = ExpressPayMock(lincoln_main_branch, frontend_base_url).install()
    mock = SaveMock(lincoln_main_branch).install()
    yield mock
    payments.assert_nothing_escaped()


@pytest.fixture
def dialog(save_mock: SaveMock, frontend_base_url: str) -> RecordPaymentDialog:
    """Record Payment for the first student who owes a standard fee, that fee chosen."""
    page = save_mock.page
    fees = FeesPage(page, frontend_base_url).open()
    fees.wait_for_ledger()
    rows = page.locator("table tbody tr").filter(has=page.get_by_role("checkbox"))
    try:
        rows.first.wait_for(state="visible", timeout=60_000)
    except Exception:  # noqa: BLE001
        pytest.skip("Fee Management on Lincoln's Main branch lists no students.")
    for index in range(min(rows.count(), ROWS_TO_TRY)):
        candidate = open_record_payment(page, frontend_base_url, rows.nth(index))
        options = candidate.fee_options()
        if options:
            candidate.choose_fee(options[0])
            return candidate
        candidate.discard()
    pytest.skip(f"None of the first {ROWS_TO_TRY} students on Lincoln's Main branch owes a standard fee.")


def _choose_method(dialog: RecordPaymentDialog, method: str) -> None:
    # Second antd select in the dialog (the first is Fees).
    dialog.root.locator(".ant-select").nth(1).click()
    dialog.page.locator(".ant-select-dropdown:not(.ant-select-dropdown-hidden)").last.locator(
        ".ant-select-item-option-content").filter(has_text=re.compile(rf"^\s*{method}\s*$")).first.click()


def _record(dialog: RecordPaymentDialog) -> None:
    dialog.root.get_by_role("button", name=re.compile(r"^\s*Record Payment\s*$", re.I)).click()


@pytest.mark.parametrize("method", ["Cash", "Mobile Money"])
def test_record_payment_sends_the_chosen_method_and_amount(
    dialog: RecordPaymentDialog, save_mock: SaveMock, method: str,
) -> None:
    _choose_method(dialog, method)
    dialog.set_amount("1")
    _record(dialog)

    expect(dialog.root).to_be_hidden(timeout=15_000)
    dialog.expect_toast(re.compile(r"Payment recorded successfully", re.I), timeout_ms=10_000)
    assert len(save_mock.sent) == 1, save_mock.sent
    sent = save_mock.sent[0]
    body = sent["body"]
    assert body.get("payment_method") == method, body
    assert float(body.get("amount")) == 1.0, body
    assert body.get("fee_id"), body
    assert body.get("payment_date"), body
    assert sent["idempotency_key"], "the save went out without an Idempotency-Key"
    assert "branch_id=" in sent["url"] and "branch_id=undefined" not in sent["url"], sent["url"]


def test_record_payment_refused_keeps_the_dialog_open(
    dialog: RecordPaymentDialog, save_mock: SaveMock,
) -> None:
    save_mock.failure = (400, "Amount exceeds outstanding fees for this student")
    _choose_method(dialog, "Cash")
    dialog.set_amount("1")
    _record(dialog)

    expect(dialog.root.get_by_text(re.compile(r"Failed to record payment|Amount exceeds", re.I)).first
           ).to_be_visible(timeout=10_000)
    expect(dialog.root).to_be_visible()
    assert len(save_mock.sent) == 1


def test_record_payment_retry_reuses_the_idempotency_key(
    dialog: RecordPaymentDialog, save_mock: SaveMock,
) -> None:
    """A retry after a failed save must not be able to record the payment twice."""
    save_mock.failure = (503, "Service unavailable")
    _choose_method(dialog, "Cash")
    dialog.set_amount("1")
    _record(dialog)
    expect(dialog.root.get_by_text(re.compile(r"Failed to record payment", re.I)).first
           ).to_be_visible(timeout=10_000)

    save_mock.failure = None
    _record(dialog)
    expect(dialog.root).to_be_hidden(timeout=15_000)
    keys = [s["idempotency_key"] for s in save_mock.sent]
    assert len(keys) == 2 and keys[0] == keys[1], keys
