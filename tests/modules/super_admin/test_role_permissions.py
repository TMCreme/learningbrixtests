"""SuperAdmin → Role Permissions (/module/role_permissions) — read-only.

Deliberately doesn't touch the "Actions" menu (edit/manage permissions):
changing a role's permissions here affects every user with that role across
the whole platform, so this only confirms the table itself renders with the
platform's default roles.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.fixtures.api_client import Credentials
from tests.pages.login import login_as
from tests.pages.super_admin.role_permissions import RolePermissionsPage

pytestmark = pytest.mark.super_admin


@pytest.fixture
def role_permissions_page(page, frontend_base_url: str, superadmin: Credentials) -> RolePermissionsPage:
    login_as(page, frontend_base_url, superadmin)
    return RolePermissionsPage(page, frontend_base_url).open()


@pytest.mark.parametrize("role_name", ["SuperAdmin", "Teacher", "Guardian", "Accountant"])
def test_default_role_is_listed(role_permissions_page: RolePermissionsPage, role_name: str) -> None:
    expect(role_permissions_page.role_row(role_name)).to_be_visible(timeout=15_000)
