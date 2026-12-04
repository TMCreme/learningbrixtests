"""SuperAdmin → Users (/module/users) — platform-wide user list, read-only."""
from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from tests.pages.base import BasePage


class UsersPage(BasePage):
    URL = "/module/users"

    def open(self) -> "UsersPage":
        super().open()
        expect(self.page.get_by_role("heading", name=re.compile(r"^\s*Users\s*$", re.I))).to_be_visible(
            timeout=15_000
        )
        return self

    def search(self, term: str) -> None:
        self.page.get_by_placeholder(re.compile(r"search by name, email or role", re.I)).fill(term)

    def find_row(self, text: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=re.compile(re.escape(text), re.I)).first
