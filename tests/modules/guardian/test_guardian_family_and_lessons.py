"""Guardian: My Family and Lessons show the guardian's own household and wards.

Read-only. My Family is checked against GET /families/me, and the Lessons
ward view against GET /wards/{id}/lessons (the calls the pages make), both as
the guardian.
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.fixtures.api_client import BackendAPI

pytestmark = pytest.mark.guardian

VISIBLE_OPTION = ".ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option-content"


def test_guardian_sees_their_family(
    guardian_page: Page, frontend_base_url: str, backend_api: BackendAPI, guardian_token: str,
) -> None:
    response = backend_api.get("/families/me", token=guardian_token)
    if response.status_code == 404:
        pytest.skip("This guardian isn't linked to a family.")
    assert response.status_code == 200, response.text[:300]
    family = response.json()

    guardian_page.goto(f"{frontend_base_url}/module/families/me")
    expect(guardian_page.get_by_role("heading", name="My Family")).to_be_visible(timeout=30_000)
    body = guardian_page.locator("body")

    def spaced(text: str) -> re.Pattern[str]:  # the browser collapses runs of spaces
        return re.compile(r"\s+".join(map(re.escape, text.split())))

    expect(body).to_contain_text(spaced(family["name"]), timeout=30_000)
    for person in family["guardians"] + family["students"]:
        expect(body).to_contain_text(spaced(person["name"]))


@pytest.fixture
def ward_lessons(backend_api: BackendAPI, guardian) -> list[dict]:
    login = backend_api.login(guardian.email, guardian.password)
    token, guardian_id = login["access_token"], login["user_profile"]["guardian_profile"]["id"]
    wards = backend_api.get(f"/guardian/{guardian_id}/wards", token=token).json()
    result = []
    for ward in wards:
        lessons = backend_api.get(f"/wards/{ward['id']}/lessons", token=token, params={"skip": 0, "limit": 25})
        assert lessons.status_code == 200, f"ward {ward['id']}: {lessons.status_code} {lessons.text[:200]}"
        user = ward.get("user") or {}
        result.append({"name": f"{user.get('first_name', '')} {user.get('other_names', '')}".strip(),
                       "lessons": lessons.json()})
    if not result:
        pytest.skip("This guardian has no wards.")
    return result


def _expect_lessons(page: Page, lessons: list[dict]) -> None:
    rows = page.locator("table tbody tr")
    if not lessons:
        expect(rows.filter(has_text=re.compile(r"No lessons", re.I)).first).to_be_visible(timeout=30_000)
        return
    expect(rows).to_have_count(len(lessons), timeout=30_000)
    for lesson in lessons:
        expect(rows.filter(has_text=lesson["title"]).first).to_be_visible()


def test_guardian_sees_each_wards_lessons(
    guardian_page: Page, frontend_base_url: str, ward_lessons: list[dict],
) -> None:
    all_lessons = [lesson for ward in ward_lessons for lesson in ward["lessons"]]
    if len(all_lessons) > 25:
        pytest.skip("More lessons than one page holds; the row count can't be compared.")
    guardian_page.goto(f"{frontend_base_url}/module/lessons")
    _expect_lessons(guardian_page, all_lessons)

    for ward in ward_lessons:
        guardian_page.locator(".ant-select").first.click()  # ward filter, before Subject
        guardian_page.locator(VISIBLE_OPTION).filter(
            has_text=re.compile(rf"^\s*{re.escape(ward['name'])}\s*$")).first.click()
        _expect_lessons(guardian_page, ward["lessons"])
