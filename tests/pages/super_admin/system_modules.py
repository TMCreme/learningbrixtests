"""SuperAdmin → Feature Flag Management, System Modules tab — read-only.

The rendered text is lowercase in the DOM ("people", "academic year and
term") and only *looks* Title Case via CSS ``text-transform: capitalize`` —
worth knowing before reaching for a case-sensitive selector here.
"""
from __future__ import annotations

import re

from playwright.sync_api import expect

from tests.pages.super_admin.feature_flag import FeatureFlagPage


class SystemModulesPage(FeatureFlagPage):
    def open_system_modules(self) -> "SystemModulesPage":
        self.open()
        self.switch_tab("Modules")
        expect(
            self.page.get_by_text(re.compile(r"\d+ total modules across \d+ categories", re.I))
        ).to_be_visible(timeout=10_000)
        return self

    def read_catalog(self) -> dict[str, set[str]]:
        """category name -> set of module names, both lowercase as rendered.

        Each category is a heading immediately followed by its own
        ``<ul>`` of module names, with the next category's heading only
        appearing after it — so the first following ``ul`` in document
        order is always this category's own list.
        """
        result: dict[str, set[str]] = {}
        headings = self.page.get_by_role("heading")
        for i in range(headings.count()):
            heading = headings.nth(i)
            name = heading.inner_text().strip().lower()
            module_list = heading.locator("xpath=following::ul[1]")
            if module_list.count() == 0:
                continue
            items = module_list.get_by_role("listitem")
            result[name] = {
                items.nth(j).inner_text().strip().lower() for j in range(items.count())
            }
        return result
