"""Fee Management → a student row's "Record Payment" dialog, and the
/payments/return page ExpressPay sends payers back to.

The dialog (smsfrontend: app/module/fees/components/PaymentModal.tsx) offers
three ways to collect a fee: "Record Payment" (cash, mobile money, bank
transfer or cheque taken in person), "Pay Online" (ExpressPay checkout in this
tab) and "Send Pay Link" (ExpressPay link texted to the guardians).
"""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

from tests.pages.base import BasePage

DIALOG_TITLE = re.compile(r"^\s*Record Fee Payment\s*$", re.I)
OPEN_DROPDOWN = ".ant-select-dropdown:not(.ant-select-dropdown-hidden)"
NO_FEES = re.compile(r"No available .* fees", re.I)
STUDENT_FEES = re.compile(r"/api/v\d+/fees/student/(?P<student_id>\d+)/fees")


class RecordPaymentDialog(BasePage):
    def __init__(self, page: Page, frontend_base_url: str, student_id: int) -> None:
        super().__init__(page, frontend_base_url)
        self.student_id = student_id

    @property
    def root(self) -> Locator:
        return self.page.get_by_role("dialog").filter(
            has=self.page.get_by_role("heading", name=DIALOG_TITLE)
        )

    def fee_select(self) -> Locator:
        # First antd select in the dialog is "Fees"; the second is Payment Method.
        return self.root.locator(".ant-select").nth(0)

    def fee_options(self) -> list[str]:
        """Names of the unpaid fees on offer. Each option renders the fee's
        name and amount on two lines; the name is the first."""
        self.fee_select().click()
        dropdown = self.page.locator(OPEN_DROPDOWN).last
        options = dropdown.locator(".ant-select-item-option")
        settled = options.first.or_(dropdown.get_by_text(NO_FEES))
        try:
            settled.first.wait_for(state="visible", timeout=10_000)
        except Exception:  # noqa: BLE001 — dropdown never settled
            pass
        names = [o.inner_text().strip().splitlines()[0].strip() for o in options.all()]
        # Escape would close the whole dialog, not just the dropdown.
        self.root.get_by_role("heading", name=DIALOG_TITLE).click()
        expect(self.page.locator(OPEN_DROPDOWN)).to_have_count(0, timeout=5_000)
        return names

    def choose_fee(self, name: str) -> None:
        self.fee_select().click()
        self.page.locator(OPEN_DROPDOWN).last.locator(".ant-select-item-option").filter(
            has_text=re.compile(re.escape(name), re.I)
        ).first.click()
        expect(self.amount_input()).not_to_have_value("", timeout=5_000)

    def amount_input(self) -> Locator:
        return self.root.locator('input[name="amount"]')

    def set_amount(self, amount: str) -> None:
        self.amount_input().fill(amount)

    def pay_online_button(self) -> Locator:
        return self.root.get_by_role("button", name=re.compile(r"Pay Online", re.I))

    def send_pay_link_button(self) -> Locator:
        return self.root.get_by_role("button", name=re.compile(r"Send Pay Link", re.I))

    def discard(self) -> None:
        self.root.get_by_role("button", name=re.compile(r"^\s*Discard\s*$", re.I)).click()
        expect(self.root).to_be_hidden(timeout=5_000)


def open_record_payment(page: Page, frontend_base_url: str, row: Locator) -> RecordPaymentDialog:
    """Open a fee-table row's action menu → "Record Payment", and wait for the
    student's own fee list to load into the dialog."""
    row.hover()
    row.locator("td").last.get_by_role("button").first.click()
    with page.expect_response(lambda r: STUDENT_FEES.search(r.url) is not None,
                              timeout=30_000) as info:
        page.get_by_role("button", name=re.compile(r"^\s*Record Payment\s*$", re.I)).first.click()
    student_id = int(STUDENT_FEES.search(info.value.url)["student_id"])
    # The response has landed; give React a beat to put it into the fee list.
    page.wait_for_timeout(1_000)
    dialog = RecordPaymentDialog(page, frontend_base_url, student_id)
    expect(dialog.root).to_be_visible(timeout=10_000)
    return dialog


class PaymentReturnPage(BasePage):
    URL = "/payments/return"

    def heading(self) -> Locator:
        return self.page.get_by_role("heading", level=1)

    def expect_heading(self, text: str | re.Pattern, timeout_ms: int = 30_000) -> None:
        pattern = text if isinstance(text, re.Pattern) else re.compile(rf"^\s*{re.escape(text)}\s*$", re.I)
        expect(self.heading()).to_have_text(pattern, timeout=timeout_ms)
