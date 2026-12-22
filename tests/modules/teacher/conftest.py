"""Fixtures for tests that log in as an existing Teacher account
(TEACHER_EMAIL / TEACHER_PASSWORD in .env; see tests/fixtures/role_accounts.py)."""
from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.role_accounts import existing_account
from tests.pages.login import login_as


@pytest.fixture(scope="session")
def teacher(backend_api: BackendAPI, settings: Settings) -> Credentials:
    return existing_account(backend_api, role="Teacher",
                            email=settings.teacher_email, password=settings.teacher_password)


@pytest.fixture
def teacher_page(page: Page, frontend_base_url: str, teacher: Credentials) -> Page:
    login_as(page, frontend_base_url, teacher)
    return page


@pytest.fixture
def teacher_token(backend_api: BackendAPI, teacher: Credentials) -> str:
    return backend_api.login(teacher.email, teacher.password)["access_token"]


@pytest.fixture
def qa_syllabus(backend_api: BackendAPI, teacher_token: str) -> Iterator[dict]:
    """A "QA Test" syllabus with room for assessment categories (Lincoln's real
    one already carries a 100% category). Same class and subject as the real
    one, in another year/term: a teacher may only manage syllabi for subjects
    they teach, and Lincoln has one class.

    Reused, not recreated: once a lesson has been attached to a syllabus, the
    backend refuses to delete it even after the lesson is deleted ("Cannot
    delete syllabus with associated lessons", found Dec 22, 2026), so one QA
    syllabus is kept and shared by every run instead of piling up new ones.
    """
    from tests.fixtures.qa_cleanup import QA_PREFIX, _items

    def is_qa(row: dict) -> bool:
        return str(row.get("name", "")).lower().startswith(QA_PREFIX.lower())

    existing = _items(backend_api.get("/syllabi/", token=teacher_token, params={"limit": 100}).json())
    real = [row for row in existing if not is_qa(row)]
    if not real:
        pytest.skip("No real syllabus to copy a class and subject from.")
    base = backend_api.get(f"/syllabi/{real[0]['id']}", token=teacher_token).json()
    terms = {t["id"]: t for t in _items(backend_api.get("/academic-term/", token=teacher_token).json())}

    def with_label(syllabus: dict) -> dict:
        term = terms.get(syllabus.get("academic_term_id")) or {}
        year = term.get("academic_year") or {}
        syllabus["label"] = (f"{str(base.get('class_name', '')).strip()} - "
                             f"{str(base.get('subject_name', '')).strip()} "
                             f"({str(term.get('name', '')).strip()} {str(year.get('name', '')).strip()})")
        return syllabus

    qa = [row for row in existing if is_qa(row)]
    if qa:
        yield with_label(backend_api.get(f"/syllabi/{qa[0]['id']}", token=teacher_token).json())
        return

    taken = {(row.get("academic_year_id"), row.get("academic_term_id")) for row in existing
             if row.get("class_id") == base["class_id"] and row.get("subject_id") == base["subject_id"]}
    for term in terms.values():
        year = term.get("academic_year") or {}
        if (year.get("id"), term.get("id")) in taken:
            continue
        response = backend_api.post("/syllabi/", token=teacher_token, json={
            "name": f"{QA_PREFIX} Syllabus {uuid.uuid4().hex[:6]}",
            "description": "Shared by the QA suite's assessment tests.",
            "class_id": base["class_id"], "subject_id": base["subject_id"],
            "academic_year_id": year.get("id"), "academic_term_id": term["id"],
            "topic_ids": [],
        })
        if response.status_code < 300:
            yield with_label(response.json())
            return
    pytest.skip("No free year/term to create a QA syllabus in.")
