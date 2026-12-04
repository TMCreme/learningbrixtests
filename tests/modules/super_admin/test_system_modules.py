"""SuperAdmin → Feature Flag Management, System Modules tab.

Regression guard for config/module_catalog.py, which claims to mirror the
backend's feature_pack_service and is the source of truth the whole suite's
scenario coverage checking is built on. It had drifted: the real app has 37
gateable modules, the catalog only tracked 32. Missing: families (people),
school_payment_config (account), reports and school_notification_config
(governance, both mandatory), reminders (general) — confirmed via the Create
Pack dialog's Required/Optional badges, not guessed.

This test re-derives the catalog from the live page so any future drift (the
backend adding/renaming a module without this file being updated) fails loud
here instead of silently under-covering the scenario matrix.
"""
from __future__ import annotations

import pytest

from config.module_catalog import CATALOG
from tests.fixtures.api_client import Credentials
from tests.pages.login import login_as
from tests.pages.super_admin.system_modules import SystemModulesPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def system_modules_page(page, frontend_base_url: str, superadmin: Credentials) -> SystemModulesPage:
    login_as(page, frontend_base_url, superadmin)
    return SystemModulesPage(page, frontend_base_url).open_system_modules()


def test_catalog_matches_live_modules(system_modules_page: SystemModulesPage) -> None:
    live = system_modules_page.read_catalog()

    catalog_by_category: dict[str, set[str]] = {}
    for module in CATALOG:
        display = module.category.replace("_", " ")
        catalog_by_category.setdefault(display, set()).add(module.key.replace("_", " "))

    missing_categories = set(catalog_by_category) - set(live)
    assert not missing_categories, (
        f"config/module_catalog.py has categories the live app doesn't: {missing_categories}"
    )

    mismatches = {}
    for category, expected_modules in catalog_by_category.items():
        live_modules = live.get(category, set())
        if expected_modules != live_modules:
            mismatches[category] = {
                "catalog_only": expected_modules - live_modules,
                "live_only": live_modules - expected_modules,
            }

    assert not mismatches, (
        "config/module_catalog.py is out of sync with the live app's System "
        f"Modules tab: {mismatches}"
    )
