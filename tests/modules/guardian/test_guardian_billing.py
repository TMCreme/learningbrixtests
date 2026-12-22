"""Guardian: Fees & Billing shows what each child owes, their invoice and their
payments, and opens invoice and receipt PDFs.

Read-only: a guardian can't pay or change anything here. Every number on screen
is checked against what the backend returns to the same guardian
(GET /billing/children and /billing/children/{id}/payments), so a card that
shows the wrong child, invoice or balance fails.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI

pytestmark = pytest.mark.guardian


def _amount(value: float) -> re.Pattern[str]:
    """The amount as the page formats it: thousands separators, optional decimals."""
    whole, cents = f"{abs(value):,.2f}".split(".")
    return re.compile(rf"{re.escape(whole)}(\.{cents})?")


@pytest.fixture
def billing(backend_api: BackendAPI, guardian_token: str) -> dict:
    response = backend_api.get("/billing/children", token=guardian_token)
    assert response.status_code == 200, response.text[:300]
    data = response.json()
    if not data.get("children"):
        pytest.skip("This guardian has no children linked.")
    return data


def test_guardian_sees_each_childs_fees(guardian_page: Page, frontend_base_url: str, billing: dict) -> None:
    guardian_page.goto(f"{frontend_base_url}/module/billing")
    expect(guardian_page.get_by_role("heading", name="Fees & Billing")).to_be_visible(timeout=30_000)

    total = guardian_page.get_by_label("Family total")
    expect(total).to_contain_text(_amount(billing["total_owed_now"]), timeout=40_000)
    expect(total).to_contain_text(f"{len(billing['children'])} child")

    cards = guardian_page.locator("article")
    expect(cards).to_have_count(len(billing["children"]), timeout=20_000)
    for child in billing["children"]:
        card = guardian_page.get_by_role("article", name=child["student_name"])
        expect(card).to_be_visible()
        if child["owed_now"] is None:
            expect(card).to_contain_text("Not enrolled this academic year.")
        else:
            expect(card).to_contain_text(_amount(child["owed_now"]))
        invoice = child.get("current_invoice")
        if invoice:
            expect(card.get_by_role("link", name=invoice["invoice_number"])).to_be_visible()
        else:
            expect(card).to_contain_text("No invoice yet.")
        if child.get("arrears_total"):
            expect(card).to_contain_text(re.compile(r"in arrears from earlier years"))
        if child.get("last_payment"):
            expect(card).to_contain_text(_amount(child["last_payment"]["amount"]))
        else:
            expect(card).to_contain_text("No payments yet.")


def test_guardian_opens_an_invoice_pdf(guardian_page: Page, frontend_base_url: str, billing: dict) -> None:
    child = next((c for c in billing["children"] if c.get("current_invoice")), None)
    if not child:
        pytest.skip("No child has an invoice.")
    invoice = child["current_invoice"]
    guardian_page.goto(f"{frontend_base_url}/module/billing")
    button = guardian_page.get_by_role("button", name=f"Download {invoice['invoice_number']} as PDF")
    expect(button).to_be_visible(timeout=40_000)
    with guardian_page.expect_response(
        lambda r: re.search(rf"/fee-invoices?/{invoice['id']}/pdf", r.url) is not None, timeout=40_000
    ) as pdf:
        button.click()
    assert pdf.value.status == 200, f"Invoice PDF link answered {pdf.value.status}: {pdf.value.text()[:200]}"


def test_guardian_sees_payments_and_opens_a_receipt(
    guardian_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    guardian_token: str, billing: dict,
) -> None:
    child = next((c for c in billing["children"] if c.get("last_payment")), None)
    if not child:
        pytest.skip("No child has a payment.")
    payments = backend_api.get(f"/billing/children/{child['student_id']}/payments",
                               token=guardian_token, params={"skip": 0, "limit": 10}).json()

    guardian_page.goto(f"{frontend_base_url}/module/billing")
    guardian_page.get_by_role("article", name=child["student_name"]).get_by_role(
        "link", name=re.compile(r"Payments and receipts")).click()
    guardian_page.wait_for_url(re.compile(rf"/module/billing/{child['student_id']}"), timeout=20_000)
    expect(guardian_page.get_by_role("heading", name=child["student_name"])).to_be_visible(timeout=30_000)

    section = guardian_page.get_by_label("Payments")
    receipts = section.get_by_role("button", name=re.compile(r"^Download receipt"))
    expect(receipts.first).to_be_visible(timeout=40_000)
    newest = payments["items"][0]
    expect(section).to_contain_text(_amount(newest["amount"]))

    with guardian_page.expect_response(
        lambda r: re.search(r"/fee-payment/\d+/receipt", r.url) is not None, timeout=40_000
    ) as receipt:
        receipts.first.click()
    assert receipt.value.status == 200, f"Receipt link answered {receipt.value.status}: {receipt.value.text()[:200]}"
