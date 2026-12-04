"""SuperAdmin → Feature Flag Management (/module/feature_flag).

Unlike every other module test, this one needs no ``provisioned_school``: a
feature pack is created and deleted directly against the SuperAdmin's own
screen, with no school creation (and therefore no synchronous welcome email)
anywhere in the path. That makes it exercisable even while backend QA mode is
off — see state/backend_patches.md and the QA mode incident report.

``FeatureFlagPage`` already existed with full create/delete/assign behaviour
implemented; nothing here had ever called it.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from config.module_catalog import CATALOG
from tests.fixtures.api_client import Credentials
from tests.fixtures.data_factories import TEST_PREFIX, run_tag
from tests.pages.login import login_as
from tests.pages.super_admin.feature_flag import FeatureFlagPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def pack_name() -> str:
    return f"{TEST_PREFIX} QA Probe Pack {run_tag()}"


@pytest.fixture
def flags_page(page, frontend_base_url: str, superadmin: Credentials) -> FeatureFlagPage:
    login_as(page, frontend_base_url, superadmin)
    return FeatureFlagPage(page, frontend_base_url).open()


def test_create_and_delete_feature_pack(flags_page: FeatureFlagPage, pack_name: str) -> None:
    """A pack can be created with a specific module subset, then removed cleanly."""
    modules = [CATALOG[0].key, CATALOG[1].key]

    flags_page.create_pack(
        name=pack_name,
        description="Created by the automated suite to probe pack CRUD.",
        modules=modules,
    )
    expect(flags_page.pack_row(pack_name)).to_be_visible(timeout=10_000)

    flags_page.delete_pack(pack_name)
    expect(flags_page.pack_row(pack_name)).to_have_count(0, timeout=10_000)


def test_feature_packs_tab_lists_existing_packs(flags_page: FeatureFlagPage) -> None:
    """Sanity check the Packs tab renders without needing any pack of our own."""
    flags_page.switch_tab("Packs")
    expect(flags_page.page.get_by_role("table").or_(
        flags_page.page.get_by_text("No feature packs", exact=False)
    )).to_be_visible(timeout=10_000)
