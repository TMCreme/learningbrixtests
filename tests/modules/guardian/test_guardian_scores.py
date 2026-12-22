"""Guardian: Student Scores shows each child's assessment scores.

Read-only. A guardian sees every ward's scores together ("All Wards"), and
picking one ward narrows the table to that child. Every row is checked against
GET /assessments/scores/ward/{id}, the same call the page makes, as the guardian.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI

pytestmark = pytest.mark.guardian

VISIBLE_OPTION = ".ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option-content"


@pytest.fixture
def wards(backend_api: BackendAPI, guardian) -> list[dict]:
    login = backend_api.login(guardian.email, guardian.password)
    token, guardian_id = login["access_token"], login["user_profile"]["guardian_profile"]["id"]
    response = backend_api.get(f"/guardian/{guardian_id}/wards", token=token)
    assert response.status_code == 200, response.text[:300]
    result = []
    for ward in response.json():
        scores = backend_api.get(f"/assessments/scores/ward/{ward['id']}", token=token)
        assert scores.status_code == 200, f"ward {ward['id']}: {scores.status_code} {scores.text[:200]}"
        name = f"{(ward.get('user') or {}).get('first_name', '')} {(ward.get('user') or {}).get('other_names', '')}".strip()
        result.append({"id": ward["id"], "name": name, "scores": scores.json()})
    if not result:
        pytest.skip("This guardian has no wards.")
    return result


def _pick_ward(page: Page, label: str) -> None:
    # The ward filter is the first antd select (Subject/Category follow it); it
    # shows the chosen ward's name once one is picked.
    page.locator(".ant-select").first.click()
    page.locator(VISIBLE_OPTION).filter(has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")).first.click()


def _expect_rows(page: Page, scores: list[dict]) -> None:
    rows = page.locator("table tbody tr")
    if not scores:
        expect(page.get_by_text("No scores found")).to_be_visible(timeout=30_000)
        return
    expect(rows).to_have_count(len(scores), timeout=30_000)
    for score in scores:
        row = rows.filter(has_text=score["assessment_name"]).first
        expect(row).to_be_visible()
        marks = f"{float(score['marks_obtained']):g}"
        expect(row).to_contain_text(re.compile(rf"(?<![\d.]){re.escape(marks)}\s*/"))


def test_guardian_sees_every_wards_scores(guardian_page: Page, frontend_base_url: str, wards: list[dict]) -> None:
    guardian_page.goto(f"{frontend_base_url}/module/student_assessment_score")
    guardian_page.get_by_role("button", name=re.compile(r"^\s*Scores\s*$")).click()

    # All Wards: every child's scores in one table.
    _expect_rows(guardian_page, [s for w in wards for s in w["scores"]])

    # One ward at a time: only that child's scores (or the empty state).
    for ward in wards:
        _pick_ward(guardian_page, ward["name"])
        _expect_rows(guardian_page, ward["scores"])
