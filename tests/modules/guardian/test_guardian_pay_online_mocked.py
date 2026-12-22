"""Guardian: pay a fee online from the invoice page, with mock data only.

A guardian reaches /module/fee_invoices/{id} from Fees & Billing (the invoice
number on a child's card). On the current invoice, every fee line with money
owing has a "Pay Online" button; it starts an ExpressPay checkout through
POST /payments/checkout and sends the guardian to ExpressPay's page.

No external requests, and nothing real is read or paid:
  * the invoice is made up (MOCK_INVOICE below) and served in the browser;
  * ExpressPayMock answers POST /payments/checkout and the status checks in
    the browser, blocks any other payments call and any ExpressPay host, and
    fails the test if anything was blocked;
  * the test code itself makes no backend calls.
Only the guardian's login and the page's own lookups (names, academic year)
reach the backend, because the app can't open without them.
"""
from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, Route, expect

from tests.fixtures.payment_mock import ExpressPayMock
from tests.pages.account.fee_payment import PaymentReturnPage

pytestmark = pytest.mark.guardian

RETURN_URL = re.compile(r"/payments/return\?ref=QA-MOCK-")

OWING = {"fee_id": 990101, "fee_name": "QA Mock Tuition", "amount": 500.0, "discount": 0.0, "net": 500.0}
SETTLED = {"fee_id": 990102, "fee_name": "QA Mock Covered Fee", "amount": 200.0, "discount": 200.0, "net": 0.0}

MOCK_INVOICE = {
    "id": 990001, "invoice_number": "QA-MOCK-INV-0001", "revision": 1, "supersedes_id": None,
    "status": "issued", "student_id": 990713, "school_branch_id": 38,
    "academic_year_id": 166, "academic_term_id": None, "class_id": 761, "class_name": "QA Mock Class",
    "trigger": "manual", "lines": [OWING, SETTLED],
    "fees_total": 700.0, "discount_total": 200.0, "brought_forward": 0.0, "payments_received": 0.0,
    "total_due": 500.0, "due_date": "2026-12-31", "issued_at": "2026-12-01T09:00:00Z",
    "delivery_status": "sent", "delivery_error": None, "revisions": [],
}
SUPERSEDED_INVOICE = {**copy.deepcopy(MOCK_INVOICE), "id": 990002, "status": "superseded"}
INVOICES = {invoice["id"]: invoice for invoice in (MOCK_INVOICE, SUPERSEDED_INVOICE)}
INVOICE_URL = re.compile(r"/api/v\d+/fee-invoices/(?P<id>99000\d)/?(\?|$)")


@pytest.fixture
def mock(guardian_page: Page, frontend_base_url: str) -> Iterator[ExpressPayMock]:
    payments = ExpressPayMock(guardian_page, frontend_base_url).install()
    served: list[int] = []

    def serve_invoice(route: Route) -> None:
        if route.request.method == "OPTIONS":
            return route.fulfill(status=204, headers=payments._cors())
        invoice_id = int(INVOICE_URL.search(route.request.url)["id"])
        served.append(invoice_id)
        route.fulfill(status=200, content_type="application/json", headers=payments._cors(),
                      body=json.dumps(INVOICES[invoice_id]))

    guardian_page.context.route(INVOICE_URL, serve_invoice)
    payments.served_invoices = served  # type: ignore[attr-defined]
    yield payments
    payments.assert_nothing_escaped()


def _open(mock: ExpressPayMock, frontend_base_url: str, invoice: dict = MOCK_INVOICE) -> Page:
    page = mock.page
    page.goto(f"{frontend_base_url}/module/fee_invoices/{invoice['id']}")
    # The desktop table's cell (the phone list's copy is in the DOM but hidden).
    expect(page.get_by_role("cell", name=OWING["fee_name"])).to_be_visible(timeout=40_000)
    assert invoice["id"] in mock.served_invoices, "the invoice was not served from the mock"  # type: ignore[attr-defined]
    return page


def _pay_buttons(page: Page):
    # The page renders a phone list and a desktop table; only one is displayed,
    # and role queries skip the hidden one.
    return page.get_by_role("button", name=re.compile(r"^\s*Pay Online\s*$"))


def _start(page: Page):
    _pay_buttons(page).first.click()
    dialog = page.get_by_role("dialog").filter(has_text="Pay Online")
    expect(dialog).to_be_visible(timeout=10_000)
    return dialog


def _confirm(dialog) -> None:
    dialog.get_by_role("button", name=re.compile(r"^\s*Pay Online\s*$")).click()


def test_pay_online_shows_only_on_lines_still_owing(mock: ExpressPayMock, frontend_base_url: str) -> None:
    page = _open(mock, frontend_base_url)
    expect(_pay_buttons(page)).to_have_count(1)
    expect(page.get_by_role("row").filter(has_text=OWING["fee_name"]).get_by_role(
        "button", name=re.compile("Pay Online"))).to_have_count(1)
    expect(page.get_by_role("row").filter(has_text=SETTLED["fee_name"]).get_by_role(
        "button", name=re.compile("Pay Online"))).to_have_count(0)


def test_guardian_pays_a_fee_and_sees_success(mock: ExpressPayMock, frontend_base_url: str) -> None:
    page = _open(mock, frontend_base_url)
    dialog = _start(page)
    expect(dialog).to_contain_text(OWING["fee_name"])
    expect(dialog.locator("input[type=number]")).to_have_value("500.00")
    _confirm(dialog)

    page.wait_for_url(RETURN_URL, timeout=20_000)
    PaymentReturnPage(page, frontend_base_url).expect_heading("Payment successful")
    assert len(mock.checkout_requests) == 1, mock.checkout_requests
    sent = mock.checkout_requests[0]
    assert sent["student_id"] == MOCK_INVOICE["student_id"], sent
    assert sent["purpose"] == "fee", sent
    assert sent["fee_id"] == OWING["fee_id"], sent
    assert float(sent["amount"]) == OWING["net"], sent
    assert sent.get("arrears_id") is None, sent


def test_part_payment_sends_the_amount_typed(mock: ExpressPayMock, frontend_base_url: str) -> None:
    page = _open(mock, frontend_base_url)
    dialog = _start(page)
    dialog.locator("input[type=number]").fill("120.50")
    _confirm(dialog)
    page.wait_for_url(RETURN_URL, timeout=20_000)
    assert float(mock.checkout_requests[0]["amount"]) == 120.5


def test_declined_payment_says_no_money_was_taken(mock: ExpressPayMock, frontend_base_url: str) -> None:
    mock.statuses = ["declined"]
    page = _open(mock, frontend_base_url)
    _confirm(_start(page))
    page.wait_for_url(RETURN_URL, timeout=20_000)
    PaymentReturnPage(page, frontend_base_url).expect_heading("Payment was not completed")
    expect(page.get_by_text(re.compile(r"No money was taken", re.I))).to_be_visible()


def test_zero_amount_is_refused_without_a_request(mock: ExpressPayMock, frontend_base_url: str) -> None:
    page = _open(mock, frontend_base_url)
    dialog = _start(page)
    dialog.locator("input[type=number]").fill("0")
    _confirm(dialog)
    expect(dialog.get_by_text("Enter an amount greater than 0.")).to_be_visible()
    assert mock.checkout_requests == []


def test_amount_over_the_balance_is_shown_on_the_amount(mock: ExpressPayMock, frontend_base_url: str) -> None:
    mock.checkout_failure = (400, "Amount exceeds outstanding fees for this student")
    page = _open(mock, frontend_base_url)
    dialog = _start(page)
    dialog.locator("input[type=number]").fill("900")
    _confirm(dialog)
    expect(dialog.get_by_text(re.compile(r"Amount exceeds outstanding fees", re.I))).to_be_visible(timeout=10_000)
    expect(dialog).to_be_visible()


def test_unfinished_payment_of_another_amount_is_explained(mock: ExpressPayMock, frontend_base_url: str) -> None:
    mock.checkout_failure = (409, "A checkout for a different amount is in progress")
    page = _open(mock, frontend_base_url)
    dialog = _start(page)
    _confirm(dialog)
    expect(dialog.get_by_text(re.compile(r"unfinished payment of a different amount", re.I)).first).to_be_visible(timeout=10_000)
    expect(dialog.get_by_role("button", name=re.compile(r"^\s*Pay Online\s*$"))).to_be_disabled()


def test_online_payment_not_set_up_hides_the_buttons(mock: ExpressPayMock, frontend_base_url: str) -> None:
    mock.checkout_failure = (400, "Online payment is not configured for this school")
    page = _open(mock, frontend_base_url)
    _confirm(_start(page))
    expect(page.get_by_text(re.compile(r"Online payment isn't available for this school", re.I)).last).to_be_visible(timeout=10_000)
    expect(_pay_buttons(page)).to_have_count(0)


def test_no_pay_online_on_an_out_of_date_invoice(mock: ExpressPayMock, frontend_base_url: str) -> None:
    page = _open(mock, frontend_base_url, SUPERSEDED_INVOICE)
    expect(_pay_buttons(page)).to_have_count(0)
