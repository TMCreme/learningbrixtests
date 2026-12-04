"""SuperAdmin → Subscription Billing (/module/feature_flag/billing)."""
from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from tests.pages.base import BasePage


class BillingPage(BasePage):
    URL = "/module/feature_flag/billing"
    STATUS_TRIGGER = re.compile(r"^(all statuses|active|expiring soon|expired|deactivated|unassigned|owing)$", re.I)

    def open(self) -> "BillingPage":
        super().open()
        expect(
            self.page.get_by_role("heading", name=re.compile(r"^\s*Subscription Billing\s*$", re.I))
        ).to_be_visible(timeout=15_000)
        return self

    def search(self, term: str) -> None:
        self.page.get_by_placeholder(re.compile(r"search schools", re.I)).fill(term)

    def filter_by_status(self, status: str) -> None:
        self.select_option_in_combobox(self.STATUS_TRIGGER, re.compile(rf"^{re.escape(status)}$", re.I))

    def school_row(self, name: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=re.compile(re.escape(name), re.I)).first
