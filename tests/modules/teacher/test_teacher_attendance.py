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


# ── Class register, with the teacher made Grade 1's class teacher for the test ──

GRADE_1_CLASS_ID = 761  # Lincoln Main's "Grade 1", the teacher's only class
GRADE_1 = "Grade 1"
BRANCH_ID = 38  # Lincoln Main


def _today_class_records(api: BackendAPI, token: str) -> list[dict]:
    response = api.get("/attendance/", token=token, params={
        "class_id": GRADE_1_CLASS_ID, "attendance_date": date.today().isoformat(), "skip": 0, "limit": 1000,
        "branch_id": BRANCH_ID})  # a SuperAdmin gets 400 "Branch ID is required" without it
    assert response.status_code == 200, f"GET /attendance/ answered {response.status_code}: {response.text[:200]}"
    return _items(response.json())


def _delete_qa_class_records(api: BackendAPI, teacher_token: str) -> None:
    """Delete today's Grade 1 records with a "QA Test" note.

    Only the class teacher may delete class attendance (even a SuperAdmin gets
    403 "Not allowed to delete this attendance record"), so this runs as the
    teacher while they still hold the class, and fails if a delete is refused.
    """
    for record in _today_class_records(api, teacher_token):
        if str(record.get("notes") or "").startswith(QA_PREFIX):
            deleted = api.delete(f"/attendance/{record['id']}", token=teacher_token)
            assert deleted.status_code < 300, (
                f"Could not delete QA attendance record {record['id']}: {deleted.status_code} {deleted.text[:200]}")


@pytest.fixture
def grade1_class_teacher(backend_api: BackendAPI, settings, teacher) -> Iterator[str]:
    """Make the test teacher Grade 1's class teacher, then undo it. Yields the
    teacher's token.

    Grade 1 has no class teacher on Lincoln (checked Dec 22, 2026), so nobody
    is displaced; if someone has been assigned since, the test skips rather
    than replace them. QA records are swept before and after (while the
    teacher still holds the class), then the class teacher is removed, leaving
    Grade 1 as it was.
    """
    admin = backend_api.login(settings.superadmin_email, settings.superadmin_password)["access_token"]
    current = backend_api.get(f"/classes/{GRADE_1_CLASS_ID}", token=admin).json()
    if current.get("class_teacher_id") is not None:
        pytest.skip(f"Grade 1 already has a class teacher ({current.get('class_teacher_name')}); not replacing them.")
    login = backend_api.login(teacher.email, teacher.password)
    token, teacher_id = login["access_token"], login["user_profile"]["teacher_profile"]["id"]
    assigned = backend_api.patch(f"/classes/{GRADE_1_CLASS_ID}/class-teacher", token=admin,
                                 json={"teacher_id": teacher_id})
    assert assigned.status_code < 300, assigned.text[:300]
    try:
        _delete_qa_class_records(backend_api, token)
        yield token
        _delete_qa_class_records(backend_api, token)
    finally:
        removed = backend_api.delete(f"/classes/{GRADE_1_CLASS_ID}/class-teacher", token=admin)
        after = backend_api.get(f"/classes/{GRADE_1_CLASS_ID}", token=admin).json()
        assert after.get("class_teacher_id") is None, (
            f"Grade 1's class teacher was not removed after the test ({removed.status_code} {removed.text[:200]}); "
            "remove it by hand."
        )


def test_class_teacher_marks_and_corrects_the_register(
    grade1_class_teacher: str,
    teacher_page: Page, frontend_base_url: str, backend_api: BackendAPI, teacher_token: str,
) -> None:
    from tests.pages.academics.attendance import COLUMN, NOT_MARKED, AttendancePage

    page = AttendancePage(teacher_page, frontend_base_url).open()
    page.expect_no_load_failure()
    expect(teacher_page.get_by_text(re.compile(r"No Class Assigned to You", re.I))).to_have_count(0)
    # Their own class is picked for them, and "All Classes" isn't offered.
    expect(teacher_page.locator(".ant-select").filter(
        has_text=re.compile(rf"^\s*{GRADE_1}\s*$"))).to_be_visible(timeout=30_000)
    page.wait_for_rows()

    # A student nobody has marked today (Lincoln rule: don't touch real marks).
    rows = teacher_page.locator("table tbody tr").filter(has=teacher_page.get_by_role("checkbox"))
    student = None
    for i in range(rows.count()):
        cells = rows.nth(i).get_by_role("cell")
        if cells.nth(COLUMN["status"]).inner_text().strip().lower() == NOT_MARKED.lower():
            student = cells.nth(COLUMN["name"]).inner_text().splitlines()[0].strip()
            break
    if not student:
        pytest.skip("Every Grade 1 student is already marked today; nothing safe to touch.")

    tag = uuid.uuid4().hex[:6]
    page.mark_attendance(student_name=student, status="Present", notes=f"{QA_PREFIX} present {tag}")
    page.expect_status(student, "Present")

    late_note = f"{QA_PREFIX} late {tag}"
    page.mark_attendance(student_name=student, status="Late", notes=late_note)
    page.expect_status(student, "Late")
    expect(page.cell(student, COLUMN["notes"])).to_contain_text(late_note)

    # One record for today: the correction edited it rather than adding another.
    mine = [r for r in _today_class_records(backend_api, teacher_token)
            if str(r.get("notes") or "").startswith(f"{QA_PREFIX} ") and tag in str(r.get("notes"))]
    assert len(mine) == 1 and mine[0]["status"] == "late", mine

    # Restore: delete it, and the register shows the student unmarked again.
    assert backend_api.delete(f"/attendance/{mine[0]['id']}", token=teacher_token).status_code < 300
    teacher_page.reload()
    page.expect_loaded()
    page.wait_for_rows()
    page.expect_status(student, NOT_MARKED)
