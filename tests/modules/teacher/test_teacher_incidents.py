"""Teacher: file an incident report on Lincoln, escalate it, then delete it.

Everything is done on screen. The report is titled "QA Test …" and names no
student, so no real pupil gets an incident on their record even for a moment.
Cleanup (before and after) deletes any "QA Test" incident left by a crashed run.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.pages.incidents.incidents import (
    BEHAVIORAL,
    SEVERITY_HIGH,
    SEVERITY_MEDIUM,
    STATUS_REPORTED,
    STATUS_UNDER_INVESTIGATION,
    IncidentsPage,
)

pytestmark = pytest.mark.teacher

BRANCH_ID = 38  # Lincoln Main
LOCATION = "QA Test corridor"
DESCRIPTION = "QA Test automated incident; deleted at the end of the run."


def _sweep(api: BackendAPI, token: str) -> None:
    delete_leftovers(api, token, list_path="/incidents/list", delete_path="/incidents/{id}",
                     name_keys=("title",), params={"skip": 0, "limit": 100})


@pytest.fixture
def incident_cleanup(backend_api: BackendAPI, teacher_token: str) -> Iterator[None]:
    _sweep(backend_api, teacher_token)
    yield
    _sweep(backend_api, teacher_token)


def test_teacher_files_an_incident(
    teacher_page: Page, frontend_base_url: str, incident_cleanup: None,
) -> None:
    title = f"{QA_PREFIX} Incident {uuid.uuid4().hex[:6]}"
    incidents = IncidentsPage(teacher_page, frontend_base_url)
    incidents.open().wait_for_table()
    incidents.expect_no_load_failure()

    incidents.start_new_incident()
    incidents.fill_incident_form(
        title=title, incident_type=BEHAVIORAL, severity=SEVERITY_MEDIUM,
        incident_date=date.today().isoformat(), incident_time="10:15",
        location=LOCATION, description=DESCRIPTION,
    )
    with teacher_page.expect_response(
        lambda r: r.request.method == "POST" and re.search(r"/incidents/?(\?|$)", r.url)
    ) as created:
        teacher_page.get_by_role("button", name=re.compile(r"Create Incident", re.I)).click()
    assert created.value.status < 300, (
        f"Creating an incident as a teacher failed: {created.value.status} {created.value.text()[:200]}. "
        "Known bug (Dec 22, 2026): POST /incidents/ on the deployed backend requires a "
        "branch_id query param, and incidentReportingHandler.createIncidentReport only "
        "adds it for SchoolAdmins."
    )
    incidents.expect_toast(re.compile(r"Incident report created successfully", re.I), timeout_ms=20_000)
    incidents.expect_incident(title, incident_type=BEHAVIORAL, severity=SEVERITY_MEDIUM,
                              status=STATUS_REPORTED)


def test_teacher_escalates_and_deletes_an_incident(
    teacher_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    teacher_token: str, incident_cleanup: None,
) -> None:
    """Edit and delete on screen. The incident is seeded over the API (with the
    branch_id the screen fails to send, see test above)."""
    title = f"{QA_PREFIX} Incident {uuid.uuid4().hex[:6]}"
    seeded = backend_api.post("/incidents/", token=teacher_token, params={"branch_id": BRANCH_ID}, json={
        "title": title, "incident_type": "behavioral", "severity": "medium",
        "incident_date": date.today().isoformat(), "incident_time": "10:15:00",
        "location": LOCATION, "description": DESCRIPTION,
        "student_ids": [], "staff_ids": [], "follow_up_required": False,
    })
    assert seeded.status_code < 300, seeded.text

    incidents = IncidentsPage(teacher_page, frontend_base_url)
    incidents.open().wait_for_table()
    incidents.expect_incident(title, incident_type=BEHAVIORAL, severity=SEVERITY_MEDIUM,
                              status=STATUS_REPORTED)
    incidents.view_details(title)
    incidents.expect_details(severity=SEVERITY_MEDIUM, status=STATUS_REPORTED,
                             incident_type=BEHAVIORAL, location=LOCATION)
    incidents.close_details()

    incidents.start_editing(title)
    incidents.expect_form_prefilled(title=title, location=LOCATION)
    incidents.fill_incident_form(status=STATUS_UNDER_INVESTIGATION, severity=SEVERITY_HIGH)
    incidents.submit_edits()
    incidents.expect_toast(re.compile(r"Incident report updated successfully", re.I), timeout_ms=20_000)
    incidents.expect_incident(title, severity=SEVERITY_HIGH, status=STATUS_UNDER_INVESTIGATION)

    incidents.open_row_menu(title)
    teacher_page.get_by_role("menuitem", name=re.compile(r"^\s*Delete\s*$", re.I)).click()
    teacher_page.locator(".ant-modal").filter(has_text="Delete Incident Report").get_by_role(
        "button", name=re.compile(r"Yes, Delete", re.I)).click()
    incidents.expect_toast(re.compile(r"Incident deleted successfully", re.I), timeout_ms=45_000)  # Heroku delete can be slow
    expect(incidents.row(title)).to_have_count(0, timeout=20_000)
