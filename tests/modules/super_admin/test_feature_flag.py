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

import uuid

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
    # run_tag() is per-process, so a per-test suffix keeps packs from
    # different tests in one run from colliding on the same name.
    return f"{TEST_PREFIX} QA Probe Pack {run_tag()}-{uuid.uuid4().hex[:6]}"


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
    flags_page.search_packs(pack_name)
    expect(flags_page.pack_row(pack_name)).to_be_visible(timeout=10_000)

    flags_page.delete_pack(pack_name)
    expect(flags_page.pack_row(pack_name)).to_have_count(0, timeout=10_000)


@pytest.fixture
def own_pack(flags_page: FeatureFlagPage, pack_name: str):
    """A throwaway pack this test owns, deleted afterwards even if the test fails.

    Yields a one-item list so a test that renames the pack can record the new
    name for teardown to find.
    """
    flags_page.create_pack(
        name=pack_name,
        description="Created by the automated suite; safe to delete.",
        modules=[CATALOG[0].key],
    )
    current = [pack_name]
    yield current
    flags_page.open()
    flags_page.search_packs(current[0])
    try:
        expect(flags_page.pack_row(current[0])).to_be_visible(timeout=15_000)
    except AssertionError:
        return  # already gone
    flags_page.delete_pack(current[0])


def test_edit_pack_renames_and_updates_description(
    flags_page: FeatureFlagPage, own_pack: list[str]
) -> None:
    """Edit Pack saves a new name and description, shown back on the Packs table."""
    new_name = f"{own_pack[0]} Edited"
    new_description = "Edited by the automated suite."

    flags_page.edit_pack(own_pack[0], new_name=new_name, new_description=new_description)
    own_pack[0] = new_name

    flags_page.search_packs(new_name)
    row = flags_page.pack_row(new_name)
    expect(row).to_be_visible(timeout=10_000)
    expect(row).to_contain_text(new_description)


def test_set_pricing_shows_on_pack_row(flags_page: FeatureFlagPage, own_pack: list[str]) -> None:
    """Set Pricing saves a price and interval, and the Packs table shows both."""
    flags_page.set_pricing(own_pack[0], price="1250", interval="Annually")

    flags_page.search_packs(own_pack[0])
    row = flags_page.pack_row(own_pack[0])
    expect(row).to_contain_text("1,250.00", timeout=10_000)
    expect(row).to_contain_text("Annually")


def test_feature_packs_tab_lists_existing_packs(flags_page: FeatureFlagPage) -> None:
    """Sanity check the Packs tab renders without needing any pack of our own."""
    flags_page.switch_tab("Packs")
    expect(flags_page.page.get_by_role("table").or_(
        flags_page.page.get_by_text("No feature packs", exact=False)
    )).to_be_visible(timeout=10_000)
