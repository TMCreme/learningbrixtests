"""Teacher: take a lesson's attendance on Lincoln, then remove it again.

Why lesson (subject) attendance and not the class register: Lincoln's teacher
is not the class teacher of any class. Picking their own class (Grade 1) on
/module/attendance shows "No Class Assigned to You", and marking a student
listed under "All Classes" is refused with 403 "Only the class teacher can
manage this class's class attendance". Subject attendance is what this teacher
can actually take: it is marked per lesson at /module/lessons/attendance/{id}.

Lincoln rule (mark, then restore): the attendance goes on a "QA Test" lesson
created for today on the teacher's real English syllabus (the only one whose
students are enrolled for the year). Cleanup deletes the attendance records on
QA lessons and then the lessons, so nothing is left on any real lesson.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, _items

pytestmark = pytest.mark.teacher


def _qa_lessons(api: BackendAPI, token: str) -> list[dict]:
    return [lesson for lesson in _items(api.get("/lessons/", token=token, params={"limit": 100}).json())
            if str(lesson.get("title", "")).startswith(QA_PREFIX)]


def _lesson_records(api: BackendAPI, token: str, lesson_id: int) -> list[dict]:
    response = api.get("/attendance/", token=token, params={"skip": 0, "limit": 1000,
                                                             "attendance_date": date.today().isoformat()})
    return [r for r in _items(response.json()) if r.get("lesson_id") == lesson_id]


def _sweep(api: BackendAPI, token: str) -> None:
    for lesson in _qa_lessons(api, token):
        for record in _lesson_records(api, token, lesson["id"]):
            api.delete(f"/attendance/{record['id']}", token=token)
        api.delete(f"/lessons/{lesson['id']}", token=token)


@pytest.fixture
def qa_lesson(backend_api: BackendAPI, teacher_token: str, teacher) -> Iterator[dict]:
    _sweep(backend_api, teacher_token)
    real = [s for s in _items(backend_api.get("/syllabi/", token=teacher_token, params={"limit": 100}).json())
            if not str(s.get("name", "")).startswith(QA_PREFIX)]
    if not real:
        pytest.skip("The teacher has no syllabus to hang a lesson on.")
    syllabus = backend_api.get(f"/syllabi/{real[0]['id']}", token=teacher_token).json()
    # Only the lesson's own teacher may take its attendance; the lesson form
    # fills this from the profile, so the API call has to as well.
    profile = backend_api.login(teacher.email, teacher.password)["user_profile"]
    response = backend_api.post("/lessons/", token=teacher_token, json={
        "teacher_id": profile["teacher_profile"]["id"],
        "title": f"{QA_PREFIX} Attendance Lesson {uuid.uuid4().hex[:6]}",
        "lesson_type": "adhoc", "syllabus_id": syllabus["id"],
        "subject_id": syllabus["subject_id"], "class_id": syllabus["class_id"],
        "scheduled_date": date.today().isoformat(), "scheduled_time": "09:00",
        "duration_minutes": 40,
    })
    assert response.status_code < 300, response.text
    yield response.json()
    _sweep(backend_api, teacher_token)


def test_teacher_takes_lesson_attendance(
    teacher_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    teacher_token: str, qa_lesson: dict,
) -> None:
    teacher_page.goto(f"{frontend_base_url}/module/lessons/attendance/{qa_lesson['id']}")
    rows = teacher_page.locator("table tbody tr").filter(has=teacher_page.get_by_role("checkbox"))
    expect(rows.first).to_be_visible(timeout=40_000)
    student_count = rows.count()

    # Leave the first student present with a note; untick the second (absent).
    note = f"{QA_PREFIX} note {uuid.uuid4().hex[:6]}"
    rows.first.get_by_placeholder("Add note...").fill(note)
    if student_count > 1:
        rows.nth(1).get_by_role("checkbox").click()

    teacher_page.get_by_role("button", name=re.compile(r"Submit Attendance", re.I)).click()
    teacher_page.locator(".ant-modal-confirm").get_by_role(
        "button", name=re.compile(r"^\s*Submit\s*$", re.I)).click()
    expect(teacher_page.get_by_text(re.compile(r"Attendance marked successfully", re.I)).last
           ).to_be_visible(timeout=30_000)
    teacher_page.wait_for_url(re.compile(r"/module/lessons(?:$|[?#])"), timeout=30_000)

    records = _lesson_records(backend_api, teacher_token, qa_lesson["id"])
    assert len(records) == student_count, records
    statuses = sorted(r["status"] for r in records)
    assert statuses.count("absent") == (1 if student_count > 1 else 0), statuses
    assert any(r.get("notes") == note and r["status"] == "present" for r in records), records


def test_teacher_without_a_class_sees_no_class_register(teacher_page: Page, frontend_base_url: str) -> None:
    """Lincoln's teacher is class teacher of no class, so Class Attendance goes
    straight to "No Class Assigned to You": no "All Classes" option and no
    student rows they would be refused (403) for marking."""
    teacher_page.goto(f"{frontend_base_url}/module/attendance")
    expect(teacher_page.get_by_text(re.compile(r"No Class Assigned to You", re.I))).to_be_visible(timeout=40_000)
    expect(teacher_page.locator("table tbody tr").filter(has=teacher_page.get_by_role("checkbox"))).to_have_count(0)
    expect(teacher_page.get_by_text(re.compile(r"^\s*All Classes\s*$"))).to_have_count(0)
    teacher_page.get_by_role("button", name=re.compile(r"Switch to Subject Attendance", re.I)).click()
    expect(teacher_page.get_by_text(re.compile(r"No Class Assigned to You", re.I))).to_have_count(0, timeout=15_000)
