"""SuperAdmin → Role Permissions (/module/role_permissions) — read-only.

Changing a role's permissions here affects every user with that role across
the whole platform, so this page object deliberately exposes no write action
— only enough to confirm the table renders with the roles it should have.
"""
from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from tests.pages.base import BasePage


class RolePermissionsPage(BasePage):
    URL = "/module/role_permissions"

    def open(self) -> "RolePermissionsPage":
        super().open()
        expect(
            self.page.get_by_role("heading", name=re.compile(r"^\s*Role Permissions\s*$", re.I))
        ).to_be_visible(timeout=15_000)
        return self

    def role_row(self, role_name: str) -> Locator:
        """Match the row by its leading role name.

        The role name abuts the first permission badge's text directly in the
        DOM (no separating whitespace — e.g. "SuperAdminread_subjectsRead..."),
        so a trailing ``\\b`` never matches: both characters are word
        characters and no boundary exists between them.
        """
        return self.page.get_by_role("row").filter(
            has_text=re.compile(rf"^\s*{re.escape(role_name)}", re.I)
        ).first
