"""Online fee payments (ExpressPay), with ExpressPay mocked out.

Run in the SchoolAdmin console (SuperAdmin "View School" of Lincoln
International School, Main branch) on Fee Management → a student's "Record
Payment" dialog — the screen staff collect fees on.

Nothing here reaches ExpressPay or moves money: ``ExpressPayMock``
(tests/fixtures/payment_mock.py) answers the app's checkout, send-link and
status calls in the browser, and blocks anything else payment-related. So
these tests check what the *app* does with each ExpressPay outcome — the
request it sends, where it takes the payer, and what it shows for approved,
declined, provider-error, still-pending and refused checkouts. The backend's
own side (recording the payment, balances, ExpressPay's callback) is not
exercised; no fee or balance changes.
"""
from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.payment_mock import ExpressPayMock
from tests.pages.account.fee_payment import (
    PaymentReturnPage,
    RecordPaymentDialog,
    open_record_payment,
)
from tests.pages.account.fees import FeesPage

pytestmark = [pytest.mark.super_admin, pytest.mark.school_admin]

RETURN_URL = re.compile(r"/payments/return\?ref=QA-MOCK-")
ROWS_TO_TRY = 10


@pytest.fixture
def mock(lincoln_main_branch: Page, frontend_base_url: str) -> Iterator[ExpressPayMock]:
    payment_mock = ExpressPayMock(lincoln_main_branch, frontend_base_url).install()
    yield payment_mock
    payment_mock.assert_nothing_escaped()


@pytest.fixture
def dialog(mock: ExpressPayMock, frontend_base_url: str) -> RecordPaymentDialog:
    """The Record Payment dialog of the first student who owes a standard fee,
    with that fee chosen (the amount field prefills with what is owed)."""
    page = mock.page
    fees = FeesPage(page, frontend_base_url).open()
    fees.wait_for_ledger()
    # Student rows carry a select checkbox; expanded payment rows do not.
    rows = page.locator("table tbody tr").filter(has=page.get_by_role("checkbox"))
    # wait_for_ledger can settle on the empty state the table shows while it
    # is still fetching, so wait for real student rows. The fee list
    # (/fee-payment/history) has taken over 30s on the Heroku backend.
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


def _amount(dialog: RecordPaymentDialog) -> float:
    return float(dialog.amount_input().input_value())


# ─────────────────────── Pay Online: the outcomes ───────────────────────


def test_pay_online_approved_shows_success(dialog: RecordPaymentDialog, mock: ExpressPayMock) -> None:
    amount = _amount(dialog)
    dialog.pay_online_button().click()

    page = mock.page
    page.wait_for_url(RETURN_URL, timeout=20_000)
    result = PaymentReturnPage(page, dialog.frontend_base_url)
    result.expect_heading("Payment successful")
    expect(page.get_by_text(re.compile(rf"{amount:,.2f}.*was recorded", re.I))).to_be_visible()

    assert len(mock.checkout_requests) == 1
    sent = mock.checkout_requests[0]
    assert sent["student_id"] == dialog.student_id
    assert sent["purpose"] == "fee"
    assert float(sent["amount"]) == amount
    assert isinstance(sent.get("fee_id"), int) and sent["fee_id"] > 0

    page.get_by_role("link", name=re.compile(r"Back to Fee Management", re.I)).click()
    page.wait_for_url(re.compile(r"/module/fees"), timeout=20_000)


@pytest.mark.parametrize(
    ("status", "heading", "message"),
    [
        ("declined", "Payment was not completed", r"cancelled or declined\. No money was taken"),
        ("error", "Something went wrong", r"payment provider reported an error"),
    ],
)
def test_pay_online_unsuccessful_outcomes(
    dialog: RecordPaymentDialog, mock: ExpressPayMock, status: str, heading: str, message: str
) -> None:
    mock.statuses = [status]
    dialog.pay_online_button().click()

    mock.page.wait_for_url(RETURN_URL, timeout=20_000)
    PaymentReturnPage(mock.page, dialog.frontend_base_url).expect_heading(heading)
    expect(mock.page.get_by_text(re.compile(message, re.I))).to_be_visible()


def test_pay_online_keeps_polling_while_pending(dialog: RecordPaymentDialog, mock: ExpressPayMock) -> None:
    """ExpressPay often confirms a few seconds late: the return page shows
    "Confirming" and keeps polling (every 3s at first) until it settles."""
    mock.statuses = ["pending", "pending", "approved"]
    dialog.pay_online_button().click()

    result = PaymentReturnPage(mock.page, dialog.frontend_base_url)
    mock.page.wait_for_url(RETURN_URL, timeout=20_000)
    result.expect_heading("Confirming your payment…", timeout_ms=10_000)
    result.expect_heading("Payment successful", timeout_ms=30_000)
    assert len(mock.status_polls) >= 3


def test_pay_online_part_payment_sends_the_entered_amount(
    dialog: RecordPaymentDialog, mock: ExpressPayMock
) -> None:
    part = round(_amount(dialog) / 2, 2)
    if part <= 0:
        pytest.skip("The chosen fee has nothing owing to split.")
    dialog.set_amount(f"{part:.2f}")
    dialog.pay_online_button().click()

    mock.page.wait_for_url(RETURN_URL, timeout=20_000)
    assert float(mock.checkout_requests[0]["amount"]) == part


# ──────────────────── Pay Online: checkout refused ──────────────────────


RAW_CREDENTIALS_ERROR = (
    "ExpressPay checkout initiation failed: "
    "{'status': 4, 'message': 'Invalid API Credentials. IP - 34.242.1.183'}"
)


def test_bad_provider_credentials_show_a_plain_message(
    dialog: RecordPaymentDialog, mock: ExpressPayMock
) -> None:
    """The backend passes ExpressPay's raw error through; staff should see what
    to do, not the provider payload or the server's IP."""
    mock.checkout_failure = (502, RAW_CREDENTIALS_ERROR)
    dialog.pay_online_button().click()

    expect(dialog.root.get_by_text(
        re.compile(r"payment provider credentials look invalid", re.I)
    )).to_be_visible(timeout=10_000)
    expect(mock.page.get_by_text(re.compile(r"34\.242\.1\.183|Invalid API Credentials"))).to_have_count(0)
    expect(mock.page).to_have_url(re.compile(r"/module/fees"))


def test_online_payment_not_set_up_hides_the_online_buttons(
    dialog: RecordPaymentDialog, mock: ExpressPayMock
) -> None:
    mock.checkout_failure = (400, "Online payments are not configured for this school")
    dialog.pay_online_button().click()

    expect(mock.page.get_by_text(
        re.compile(r"Online payment isn't set up for this school yet", re.I)
    ).first).to_be_visible(timeout=10_000)
    expect(dialog.pay_online_button()).to_have_count(0)
    expect(dialog.send_pay_link_button()).to_have_count(0)


def test_unfinished_checkout_of_another_amount_is_explained(
    dialog: RecordPaymentDialog, mock: ExpressPayMock
) -> None:
    mock.checkout_failure = (409, "A checkout for a different amount is already in progress")
    dialog.pay_online_button().click()

    expect(dialog.root.get_by_text(
        re.compile(r"unfinished payment of a different amount", re.I)
    )).to_be_visible(timeout=10_000)
    expect(mock.page).to_have_url(re.compile(r"/module/fees"))


def test_amount_over_the_balance_is_shown_in_the_dialog(
    dialog: RecordPaymentDialog, mock: ExpressPayMock
) -> None:
    mock.checkout_failure = (400, "Amount exceeds outstanding fees for this student")
    dialog.pay_online_button().click()

    expect(dialog.root.get_by_text(
        re.compile(r"Amount exceeds outstanding fees", re.I)
    )).to_be_visible(timeout=10_000)


# ─────────────────────────── Send Pay Link ──────────────────────────────


def test_send_pay_link_confirms_and_shows_the_link(dialog: RecordPaymentDialog, mock: ExpressPayMock) -> None:
    amount = _amount(dialog)
    dialog.send_pay_link_button().click()

    expect(mock.page.get_by_text(re.compile(r"Link sent to the guardians", re.I)).first).to_be_visible(
        timeout=10_000
    )
    link = dialog.root.locator("input[readonly]")
    expect(link).to_have_value(RETURN_URL)
    expect(mock.page).to_have_url(re.compile(r"/module/fees"))

    assert len(mock.send_link_requests) == 1
    sent = mock.send_link_requests[0]
    assert sent["student_id"] == dialog.student_id
    assert float(sent["amount"]) == amount
    assert not mock.checkout_requests


# ──────────────────────── the return page alone ─────────────────────────


@pytest.mark.parametrize(
    ("status_failure", "heading"),
    [(404, "Transaction not found"), (403, "Can't view this payment"), (500, "Something went wrong")],
)
def test_return_page_when_status_check_fails(
    mock: ExpressPayMock, frontend_base_url: str, status_failure: int, heading: str
) -> None:
    mock.status_failure = status_failure
    mock.page.goto(mock.return_url("QA-MOCK-UNKNOWN"))
    PaymentReturnPage(mock.page, frontend_base_url).expect_heading(heading)


def test_return_page_without_a_reference(mock: ExpressPayMock, frontend_base_url: str) -> None:
    result = PaymentReturnPage(mock.page, frontend_base_url).open()
    result.expect_heading("Missing payment reference")
    assert not mock.status_polls
