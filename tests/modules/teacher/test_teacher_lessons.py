"""Teacher → Lessons: create, read, update and delete a lesson plan, as a real
Teacher on Lincoln International School.

The lesson is named with the QA prefix and deleted by the test itself; any copy
a failed run left behind is deleted through the API before and after.
The class, subject, syllabus and topic are the first ones the teacher's own
form offers, so the test follows whatever this teacher actually teaches.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.academics.lessons import COLUMN, STATUS_LABELS, LessonsPage

pytestmark = pytest.mark.teacher

ANY = re.compile(r".+")


@pytest.fixture
def lesson_cleanup(backend_api: BackendAPI, teacher: Credentials) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(teacher.email, teacher.password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/lessons/",
                         delete_path="/lessons/{id}/", name_keys=("title",))
    sweep()
    yield
    sweep()


def test_teacher_creates_edits_and_deletes_a_lesson(
    teacher_page: Page, frontend_base_url: str, lesson_cleanup: None
) -> None:
    page = teacher_page
    title = f"{QA_PREFIX} Lesson {uuid.uuid4().hex[:6]}"
    lessons = LessonsPage(page, frontend_base_url).open()
    lessons.expect_no_load_failure()

    # Create
    lessons.open_create_form()
    lessons.fill_form(title=title, class_name=ANY, subject_name=ANY,
                      syllabus_name=ANY, topic_name=ANY)
    lessons.fill_form(
        scheduled_date=(date.today() + timedelta(days=3)).isoformat(),
        scheduled_time="09:30",
        duration_minutes=40,
        objectives="Pupils can name the parts of a plant.",
        description="Short introduction to plant parts.",
        lesson_structure="1. Starter 2. Main activity 3. Plenary",
        homework="Draw and label a plant.",
    )
    lessons.submit_create()

    # Read: the register row, then the detail page
    lessons.search(title)
    lessons.expect_row(title)
    expect(lessons.cell(title, COLUMN["teacher"])).to_contain_text(re.compile(r"\S"))
    lessons.expect_status(title, STATUS_LABELS["planned"])
    lessons.expect_approval(title, "pending")  # a teacher's plan awaits approval
    lessons.open_details(title)
    lessons.expect_detail_section("objectives", "Pupils can name the parts of a plant.")
    lessons.expect_detail_section("homework", "Draw and label a plant.")

    # Update
    lessons.open()
    lessons.search(title)
    lessons.open_edit_form(title)
    lessons.fill_form(duration_minutes=60, status=STATUS_LABELS["completed"])
    lessons.submit_update()
    lessons.search(title)
    lessons.expect_status(title, STATUS_LABELS["completed"])

    # Delete
    lessons.delete_lesson(title)
