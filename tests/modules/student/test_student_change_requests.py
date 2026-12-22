"""Student: see their own change request on "My Change Requests", then withdraw it.

Same flow as the teacher's (see tests/modules/teacher/test_teacher_change_requests.py
for why the request is filed over the API). Lincoln rule: change requests may only
be filed if they can be withdrawn; this one is withdrawn on screen, and cleanup
withdraws any "QA Test" request still pending.
"""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from config.settings import Settings
from tests.fixtures.api_client import BackendAPI
from tests.modules.teacher.test_teacher_change_requests import (
    _withdraw_qa,
    file_qa_request,
    view_and_withdraw,
)

pytestmark = pytest.mark.student


@pytest.fixture
def student_token(backend_api: BackendAPI, settings: Settings) -> str:
    return backend_api.login(settings.student_email, settings.student_password)["access_token"]


@pytest.fixture
def student_change_request(backend_api: BackendAPI, student_token: str) -> Iterator[dict]:
    yield file_qa_request(backend_api, student_token)
    _withdraw_qa(backend_api, student_token)


def test_student_views_and_withdraws_change_request(
    student_page: Page, frontend_base_url: str, backend_api: BackendAPI,
    student_token: str, student_change_request: dict,
) -> None:
    view_and_withdraw(student_page, frontend_base_url, backend_api, student_token, student_change_request)
