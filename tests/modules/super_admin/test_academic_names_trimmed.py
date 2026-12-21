"""Academic year and term names are trimmed before they are saved.

Lincoln's existing syllabus pointed at a term stored as "Second term " (found
Dec 20, 2026). The frontend now trims the name on create and update
(academic_year_and_term/page.tsx). These tests pad a name with spaces in the
Edit dialog and check what the browser sends.

Nothing is saved: the update request is caught in the browser, checked, and
answered with a fake success, so Lincoln's real years and terms never change.
Any other write to the academic year/term API fails the test.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest
from playwright.sync_api import Page, Route, expect

from tests.pages.school_admin.academic_year import (
    EDIT_ITEM,
    EDIT_TERM_MODAL,
    EDIT_YEAR_MODAL,
    NAME_FIELD,
    UPDATE_BUTTON,
    AcademicYearTermPage,
)

UPDATE_URL = re.compile(r"/api/v1/academic-(year|term)/(\d+)(\?.*)?$")
ACADEMIC_WRITES = re.compile(r"/api/v1/academic-(year|term)")


@dataclass
class CapturedUpdates:
    bodies: list[dict] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)


@pytest.fixture
def captured_updates(lincoln_main_branch: Page) -> Iterator[CapturedUpdates]:
    captured = CapturedUpdates()

    def handle(route: Route) -> None:
        request = route.request
        if request.method == "GET":
            route.continue_()
            return
        match = UPDATE_URL.search(request.url)
        if request.method == "PUT" and match and "/activate/" not in request.url:
            body = request.post_data_json or {}
            captured.bodies.append(body)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({**body, "id": int(match.group(2))}),
            )
            return
        captured.blocked.append(f"{request.method} {request.url}")
        route.abort()

    lincoln_main_branch.route(ACADEMIC_WRITES, handle)
    yield captured
    assert not captured.blocked, "Unexpected academic year/term writes:\n  " + "\n  ".join(captured.blocked)


def _first_name(page: Page) -> str:
    """The Name cell of the first row in the visible table."""
    cell = page.locator("table tbody tr").first.locator("td").first
    expect(cell).to_be_visible(timeout=30_000)
    return cell.inner_text().splitlines()[0].strip()


def _edit_with_padding(page: Page, modal_title: re.Pattern, captured: CapturedUpdates) -> str:
    name = _first_name(page)
    row = page.locator("table tbody tr").first
    row.get_by_role("button").last.click()
    page.get_by_role("menuitem", name=EDIT_ITEM).first.click()

    modal = page.locator(".ant-modal").filter(has_text=modal_title).last
    expect(modal).to_be_visible(timeout=10_000)
    modal.get_by_label(NAME_FIELD).first.fill(f"   {name}   ")
    modal.get_by_role("button", name=UPDATE_BUTTON).last.click()
    expect(modal).to_be_hidden(timeout=15_000)
    assert captured.bodies, "Clicking Update sent no update request"
    return name


def test_year_name_is_trimmed_on_update(
    lincoln_main_branch: Page, frontend_base_url: str, captured_updates: CapturedUpdates
) -> None:
    page = AcademicYearTermPage(lincoln_main_branch, frontend_base_url).open()
    page.show_years()
    name = _edit_with_padding(lincoln_main_branch, EDIT_YEAR_MODAL, captured_updates)
    assert captured_updates.bodies[-1].get("name") == name, (
        f"Year saved as {captured_updates.bodies[-1].get('name')!r}, expected {name!r}"
    )


def test_term_name_is_trimmed_on_update(
    lincoln_main_branch: Page, frontend_base_url: str, captured_updates: CapturedUpdates
) -> None:
    page = AcademicYearTermPage(lincoln_main_branch, frontend_base_url).open()
    page.show_terms()
    name = _edit_with_padding(lincoln_main_branch, EDIT_TERM_MODAL, captured_updates)
    assert captured_updates.bodies[-1].get("name") == name, (
        f"Term saved as {captured_updates.bodies[-1].get('name')!r}, expected {name!r}"
    )
