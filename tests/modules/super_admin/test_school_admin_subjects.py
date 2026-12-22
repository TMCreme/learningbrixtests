"""SchoolAdmin: add, rename and delete a subject on Lincoln's Main branch.

Run in the SchoolAdmin console (SuperAdmin "View School" of Lincoln, Main
branch). Covers the Dec 20 delete fix: deleting a subject answers 204 with an
empty body, and the page used to wait for a body before closing the dialog and
showing "Subject deleted".

Lincoln rule: the subject is named "QA Test …" and deleted by the test;
cleanup (before and after) deletes any QA subject left by a crashed run. It is
attached to no class, so no real class or timetable is touched.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.academics.subjects import SubjectsPage

pytestmark = [pytest.mark.super_admin, pytest.mark.school_admin]

BRANCH_ID = 38  # Lincoln Main


@pytest.fixture
def subject_cleanup(backend_api: BackendAPI, settings: Settings) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(settings.superadmin_email, settings.superadmin_password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/subjects/", delete_path="/subjects/{id}",
                         name_keys=("name",), params={"branch_id": BRANCH_ID, "skip": 0, "limit": 200})
    sweep()
    yield
    sweep()


def test_school_admin_adds_renames_and_deletes_a_subject(
    subject_cleanup: None, lincoln_main_branch: Page, frontend_base_url: str,
) -> None:
    tag = uuid.uuid4().hex[:6]
    name = f"{QA_PREFIX} Subject {tag}"
    renamed = f"{QA_PREFIX} Subject Renamed {tag}"
    page = lincoln_main_branch
    subjects = SubjectsPage(page, frontend_base_url).open()
    subjects.expect_no_load_failure()
    # GET /subjects/ ignores the search box's "search" param (backend, found
    # Dec 22, 2026), and the list is oldest first, 10 a page, so a new subject
    # would sit on a later page. Show 100 rows so it is on screen.
    page.get_by_role("combobox", name="Rows per page").click()
    page.get_by_role("option", name="100").click()
    expect(page.get_by_role("combobox", name="Rows per page")).to_contain_text("100")

    subjects.create_subject(name=name, classes=[], description="QA Test subject, deleted by the test.")
    subjects.search("")
    expect(subjects.cell(name, "name")).to_have_text(name, timeout=20_000)

    subjects.edit_subject(name=name, new_name=renamed, description="QA Test subject, renamed.")
    expect(subjects.cell(renamed, "name")).to_have_text(renamed, timeout=20_000)
    expect(subjects.find_row(name)).to_have_count(0)

    # Asserts the confirm dialog names the subject, the "Subject deleted" toast,
    # the dialog closing, and the row leaving the register.
    subjects.delete_subject(name=renamed)
