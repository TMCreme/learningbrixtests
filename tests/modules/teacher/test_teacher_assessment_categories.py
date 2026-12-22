"""A real Teacher adds an assessment category, edits it, and deletes it.

Runs on Lincoln International School, Main branch, against its existing
syllabus. The category is named "QA Test …" and deleted at the end; a backend
sweep before and after the test removes any left behind by a failed run.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.academics.assessment_categories import AssessmentCategoriesPage

pytestmark = pytest.mark.teacher


@pytest.fixture
def category_cleanup(backend_api: BackendAPI, teacher_token: str) -> Iterator[None]:
    def sweep() -> None:
        delete_leftovers(backend_api, teacher_token, list_path="/assessments/categories",
                         delete_path="/assessments/categories/{id}", name_keys=("name",))
    sweep()
    yield
    sweep()


def test_teacher_creates_edits_and_deletes_an_assessment_category(
    teacher_page: Page, frontend_base_url: str, qa_syllabus: dict, category_cleanup: None
) -> None:
    tag = uuid.uuid4().hex[:6]
    name = f"{QA_PREFIX} Category {tag}"
    renamed = f"{QA_PREFIX} Category {tag} B"

    page = AssessmentCategoriesPage(teacher_page, frontend_base_url).open()
    page.expect_no_load_failure()
    page.expect_add_enabled()

    page.create(name=name, weight=5, description="Added by the QA suite.",
                syllabus=qa_syllabus["label"])
    page.search(name)
    expect(page.row(name)).to_be_visible(timeout=25_000)
    expect(page.row(name)).to_contain_text("Added by the QA suite.")

    page.search("")
    page.edit(name, new_name=renamed, weight=6, description="Edited by the QA suite.")
    page.search(renamed)
    expect(page.row(renamed)).to_contain_text("Edited by the QA suite.")

    page.delete(renamed)
    page.expect_no_load_failure()
