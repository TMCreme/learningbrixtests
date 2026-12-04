"""SuperAdmin → "View School" impersonation (/module/schools → /module/school_admin_dashboard).

"View School" is not a read-only detail screen: it drops the SuperAdmin into
that real school's own SchoolAdmin console, full write actions included (Add
Branch, Create Admin, a Delete button on every existing branch). That's a
materially different risk tier from everything else in this package, so this
test is deliberately narrow:

  * Runs against Lincoln International School specifically (an existing,
    already-test-flavored school — it already carries branches named "test"
    and "E2E Test Branch" from prior manual QA), chosen with the user rather
    than picked arbitrarily.
  * Creates exactly one branch, clearly named, and deletes that same branch
    before the test ends. The pre-existing "Main" branch and every other
    existing branch are read but never touched.
  * Never creates a branch admin or school admin — that passes through the
    same synchronous user-registration email path already failing everywhere
    else in this suite (see the QA mode incident report).

``BranchesPage`` already existed, built for a real SchoolAdmin login — which
has never been exercisable here since provisioning a fresh school is blocked
by that same backend issue. Impersonation via "View School" reaches the exact
same page (identical URL, identical component), so it's reused as-is rather
than duplicated.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.data_factories import TEST_PREFIX, run_tag
from tests.pages.login import login_as
from tests.pages.school_admin.branches import BranchesPage
from tests.pages.super_admin.schools import SchoolsPage

pytestmark = pytest.mark.super_admin

TARGET_SCHOOL = "Lincoln International School"


@pytest.fixture
def schools_page(page, frontend_base_url: str, superadmin: Credentials) -> SchoolsPage:
    login_as(page, frontend_base_url, superadmin)
    return SchoolsPage(page, frontend_base_url).open()


@pytest.fixture
def target_school_exists(backend_api: BackendAPI, superadmin: Credentials) -> None:
    names = {s.get("name") for s in backend_api.list_schools(token=superadmin.access_token)}
    if TARGET_SCHOOL not in names:
        pytest.skip(f"{TARGET_SCHOOL!r} is no longer on the backend.")


def test_add_and_delete_branch_via_view_school(
    schools_page: SchoolsPage, target_school_exists: None
) -> None:
    branch_name = f"{TEST_PREFIX} QA Probe Branch {run_tag()}"

    schools_page.view_school(TARGET_SCHOOL)
    branches = BranchesPage(schools_page.page, schools_page.frontend_base_url)
    branches.expect_loaded()

    # Existing branches are read, never touched, so there's something to
    # compare against after the create/delete round-trip below.
    before = branches.read_row("Main")

    branches.create_branch(name=branch_name, address="Accra", phone="")
    expect(branches.find_row(branch_name)).to_be_visible(timeout=15_000)

    branches.delete_branch(branch_name)
    expect(branches.find_row(branch_name)).to_have_count(0, timeout=15_000)

    after = branches.read_row("Main")
    assert after == before, "The pre-existing Main branch changed as a side effect of this test"

    schools_page.exit_school_view()
