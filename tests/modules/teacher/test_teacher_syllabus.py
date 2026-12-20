"""Teacher → Syllabus: create, read, update, publish, archive and delete a
syllabus, as a real Teacher on Lincoln International School.

The backend allows one syllabus per (class, subject, academic year, term), so
the test picks, from the teacher's own form, a combination no syllabus holds
yet. The QA-named syllabus is deleted by the test; any copy a failed run left
behind is deleted through the API before and after.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, _items, delete_leftovers
from tests.pages.academics.syllabi import (
    CLASS_LABEL,
    SUBJECT_LABEL,
    TERM_LABEL,
    YEAR_LABEL,
    SyllabiPage,
)

pytestmark = pytest.mark.teacher


@pytest.fixture
def syllabus_cleanup(backend_api: BackendAPI, teacher: Credentials) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(teacher.email, teacher.password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/syllabi/",
                         delete_path="/syllabi/{id}", name_keys=("name",))
    sweep()
    yield
    sweep()


@pytest.fixture
def taken_slots(backend_api: BackendAPI, teacher: Credentials, syllabus_cleanup: None) -> set[tuple]:
    token = backend_api.login(teacher.email, teacher.password)["access_token"]
    rows = _items(backend_api.get("/syllabi/", token=token, params={"skip": 0, "limit": 500}).json())
    # Names are trimmed: the backend keeps stray spaces ("Second term ").
    return {tuple(str(r.get(k) or "").strip() for k in ("class_name", "subject_name", "year_name", "term_name"))
            for r in rows}


def _base(option: str) -> str:
    """Option text without the " (Active)" the app appends to the current year/term."""
    return re.sub(r"\(active\)", "", option, flags=re.I).strip()


def test_teacher_creates_edits_publishes_archives_and_deletes_a_syllabus(
    teacher_page: Page, frontend_base_url: str, taken_slots: set[tuple]
) -> None:
    name = f"{QA_PREFIX} Syllabus {uuid.uuid4().hex[:6]}"
    syllabi = SyllabiPage(teacher_page, frontend_base_url).open()
    syllabi.expect_no_load_failure()
    syllabi.open_create_form()
    syllabi.fill_create_form(name=name, description="Term plan written by the QA suite.")

    # Find a free (class, subject, year, term) slot among the teacher's options.
    chosen = None
    for class_name in syllabi.labeled_option_texts(CLASS_LABEL):
        syllabi.fill_create_form(class_name=class_name)
        for subject in syllabi.labeled_option_texts(SUBJECT_LABEL):
            syllabi.fill_create_form(subject_name=subject)
            years = syllabi.labeled_option_texts(YEAR_LABEL)
            years.sort(key=lambda y: "(active)" not in y.lower())  # the current year first
            for year in years:
                syllabi.fill_create_form(academic_year=_base(year))
                for term in syllabi.labeled_option_texts(TERM_LABEL):
                    if (class_name.strip(), subject.strip(), _base(year), _base(term)) not in taken_slots:
                        syllabi.fill_create_form(academic_term=_base(term))
                        chosen = (class_name, subject, _base(year), _base(term))
                        break
                if chosen:
                    break
            if chosen:
                break
        if chosen:
            break
    if not chosen:
        pytest.skip("Every class/subject/term the teacher can pick already has a syllabus.")
    class_name, subject, year, term = chosen

    topics = syllabi.select_first_topics(2)
    if not topics:
        pytest.skip(f"{subject} has no topics to put in a syllabus.")

    # Create
    syllabi.submit_create()

    # Read
    syllabi.search(name)
    syllabi.expect_row(name)
    syllabi.expect_context(name, class_name=class_name, subject_name=subject)
    syllabi.expect_period(name, year=year, term=term)
    syllabi.expect_status(name, "draft")

    # Update
    syllabi.open_edit_form(name)
    syllabi.expect_topics_included(len(topics))
    syllabi.fill_edit_form(description="Term plan, revised by the QA suite.")
    syllabi.submit_update()
    syllabi.search(name)
    syllabi.expect_description(name, "Term plan, revised by the QA suite.")

    # Publish, then read the topics back from the detail view
    syllabi.publish(name)
    syllabi.expect_status(name, "published")
    syllabi.open_details(name)
    for topic in topics:
        syllabi.expect_details_topic(topic)
    syllabi.close_details()

    # Archive, then delete
    syllabi.archive_syllabus(name)
    syllabi.search(name)
    syllabi.expect_status(name, "archived")
    syllabi.delete_syllabus(name)
