"""A real Teacher sets an assessment, records a score, and cleans both up.

An assessment hangs off a lesson and takes its category from that lesson's
syllabus. The QA assessment reuses an existing lesson and category (see
assessment_setup), so only the assessment and its score are created.

On screen: create the assessment, edit its max marks, record a score for one
student in Bulk Score Entry, find and delete that score on the Score tab, then
delete the assessment.

Runs on Lincoln International School, Main branch. Everything is named
"QA Test …"; cleanup (before and after) deletes QA assessments.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, _items, delete_leftovers
from tests.pages.academics.assessments import AssessmentsPage

pytestmark = pytest.mark.teacher

VISIBLE_OPTION = ".ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option-content"


def _sweep(api: BackendAPI, token: str) -> None:
    # An assessment with scores can't be deleted (400), so scores go first.
    for a in _items(api.get("/assessments/", token=token, params={"limit": 100}).json()):
        if str(a.get("name", "")).startswith(QA_PREFIX):
            for score in _items(api.get(f"/assessments/scores/assessment/{a['id']}", token=token).json()):
                api.delete(f"/assessments/scores/{score['id']}", token=token)
    delete_leftovers(api, token, list_path="/assessments/", delete_path="/assessments/{id}",
                     name_keys=("name",))


@pytest.fixture
def assessment_setup(backend_api: BackendAPI, teacher_token: str) -> Iterator[dict]:
    """An existing (real) lesson and assessment category to hang the QA
    assessment on. Scores are only accepted for students enrolled in the class
    for the syllabus's year, which only Lincoln's real syllabus satisfies, so
    the test reuses its lesson and category and creates nothing else."""
    _sweep(backend_api, teacher_token)
    real = [a for a in _items(backend_api.get("/assessments/", token=teacher_token,
                                               params={"limit": 100}).json())
            if not str(a.get("name", "")).startswith(QA_PREFIX) and a.get("lesson_id")]
    if not real:
        pytest.skip("No existing assessment to borrow a lesson and category from.")
    lesson = backend_api.get(f"/lessons/{real[0]['lesson_id']}", token=teacher_token).json()
    category = backend_api.get(f"/assessments/categories/{real[0]['category_id']}",
                               token=teacher_token).json()
    yield {"tag": uuid.uuid4().hex[:6], "lesson": lesson["title"], "category": category["name"]}
    _sweep(backend_api, teacher_token)


def _row_menu(page: Page, row, item: str) -> None:
    row.get_by_role("button").last.click()
    page.get_by_role("menuitem", name=re.compile(rf"^\s*{item}\s*$", re.I)).first.click()


def _delete_scores(api: BackendAPI, token: str, assessment_name: str) -> None:
    for a in _items(api.get("/assessments/", token=token, params={"limit": 100}).json()):
        if a.get("name") == assessment_name:
            for score in _items(api.get(f"/assessments/scores/assessment/{a['id']}", token=token).json()):
                api.delete(f"/assessments/scores/{score['id']}", token=token)


def test_teacher_sets_an_assessment_and_records_a_score(
    teacher_page: Page, frontend_base_url: str, assessment_setup: dict,
    backend_api: BackendAPI, teacher_token: str,
) -> None:
    name = f"{QA_PREFIX} Assessment {assessment_setup['tag']}"
    page = AssessmentsPage(teacher_page, frontend_base_url).open()

    # Create
    page.create_assessment(
        name=name, lesson_title=assessment_setup["lesson"],
        category_name=assessment_setup["category"], description="Set by the QA suite.",
        max_marks=20, scheduled_date=date.today().isoformat(),
        due_date=(date.today() + timedelta(days=7)).isoformat())
    page.search(name)
    expect(page.find_row(name)).to_contain_text("20", timeout=20_000)

    # Edit
    page.edit_assessment(name=name, max_marks=25)
    expect(page.find_row(name)).to_contain_text("25", timeout=20_000)

    # Record a score for the first student in the class
    teacher_page.goto(f"{frontend_base_url}/module/assessment_score/Score/bulk-entry")
    teacher_page.locator(".ant-select").first.click()
    teacher_page.locator(VISIBLE_OPTION).filter(has_text=name).first.click()
    marks = teacher_page.get_by_placeholder("Marks").first
    expect(marks).to_be_visible(timeout=40_000)
    student = teacher_page.locator("div.grid").filter(has=marks).first.locator(".font-medium").first
    student_name = student.inner_text().strip()

    # Submitting with every mark blank sends nothing and says why.
    teacher_page.get_by_role("button", name=re.compile(r"^\s*Submit Scores\s*$", re.I)).click()
    page.expect_toast(re.compile(r"Enter marks for at least one student", re.I), timeout_ms=10_000)

    marks.fill("18")
    teacher_page.get_by_placeholder("Add remarks...").first.fill("QA score")
    with teacher_page.expect_response(
        lambda r: "/assessments/scores/bulk" in r.url and r.request.method == "POST", timeout=60_000
    ) as saved:
        teacher_page.get_by_role("button", name=re.compile(r"^\s*Submit Scores\s*$", re.I)).click()
    response = saved.value
    assert response.ok, f"POST /assessments/scores/bulk answered {response.status}: {response.text()[:300]}"
    page.expect_toast(re.compile(r"Scores recorded successfully", re.I), timeout_ms=25_000)

    # Only the one student given marks got a score; blank rows were not sent.
    sent = response.request.post_data_json or {}
    blank_scored = [s for s in sent.get("scores", []) if s.get("marks_obtained") != 18]

    # Find it on the Score tab, edit it, then delete it
    teacher_page.goto(f"{frontend_base_url}/module/assessment_score?tab=score")
    score_select = teacher_page.locator(".ant-select").filter(
        has_text=re.compile(r"Select Assessment|All", re.I)).first
    score_select.click()
    teacher_page.locator(VISIBLE_OPTION).filter(has_text=name).first.click()
    rows = teacher_page.locator("table tbody tr")
    row = rows.filter(has_text=student_name).first
    expect(row).to_contain_text("18", timeout=30_000)

    _row_menu(teacher_page, row, "Edit Score")
    modal = teacher_page.locator(".ant-modal").filter(has_text="Edit Student Score").last
    expect(modal).to_be_visible(timeout=15_000)
    modal.locator(".ant-input-number input").first.fill("20")
    modal.locator("button[type=submit]").click()
    page.expect_toast(re.compile(r"Score updated successfully", re.I), timeout_ms=25_000)
    expect(row).to_contain_text("20", timeout=30_000)

    _row_menu(teacher_page, row, "Delete Record")
    teacher_page.locator(".ant-modal-confirm").get_by_role(
        "button", name=re.compile(r"Yes, Delete", re.I)).click()
    page.expect_toast(re.compile(r"Score record deleted successfully", re.I), timeout_ms=25_000)

    # Delete the assessment (any stray scores first, so the delete is allowed)
    _delete_scores(backend_api, teacher_token, name)
    teacher_page.goto(f"{frontend_base_url}/module/assessment_score")
    page.expect_loaded()
    page.search(name)
    page.open_row_menu(name)
    teacher_page.get_by_role("menuitem", name=re.compile(r"^\s*Delete\s*$", re.I)).first.click()
    teacher_page.locator(".ant-modal-confirm").get_by_role(
        "button", name=re.compile(r"Yes, Delete", re.I)).click()
    page.expect_toast(re.compile(r"Assessment deleted successfully", re.I), timeout_ms=25_000)
    expect(page.find_row(name)).to_have_count(0, timeout=20_000)

    assert not blank_scored, (
        "Bulk Score Entry sent scores for students whose marks were left blank: "
        f"{blank_scored}. Only rows with marks entered should be sent."
    )
