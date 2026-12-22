"""Page object for Academics → Assessment Category (/module/assessment_category).

A register of grading categories, each tied to a syllabus with a weight
percentage. Add and Edit are antd modals ("Add Assessment Category", "Edit
Assessment Category"); the row "…" menu is a Radix dropdown (View Details,
Edit, Delete); Delete confirms in an antd modal ("Delete Assessment Category").
"""
from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from tests.pages.base import BasePage

ADD_BUTTON = re.compile(r"^\s*Add Category\s*$", re.I)
ADD_MODAL = "Add Assessment Category"
EDIT_MODAL = "Edit Assessment Category"
DELETE_MODAL = "Delete Assessment Category"
SEARCH_PLACEHOLDER = re.compile(r"Search by category name", re.I)
LOAD_FAILURE = re.compile(r"Failed to load assessment categories", re.I)

CREATED_TOAST = re.compile(r"Assessment category created successfully", re.I)
UPDATED_TOAST = re.compile(r"Assessment category updated successfully", re.I)
DELETED_TOAST = re.compile(r"Assessment category deleted successfully", re.I)

VISIBLE_OPTION = ".ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option-content"


class AssessmentCategoriesPage(BasePage):
    URL = "/module/assessment_category"

    def open(self) -> "AssessmentCategoriesPage":
        super().open()
        expect(self.page.get_by_role("button", name=ADD_BUTTON).or_(
            self.page.locator("table")).first).to_be_visible(timeout=40_000)
        return self

    def expect_no_load_failure(self) -> None:
        expect(self.page.get_by_text(LOAD_FAILURE)).to_have_count(0)

    def expect_add_enabled(self) -> None:
        expect(self.page.get_by_role("button", name=ADD_BUTTON).first).to_be_enabled(timeout=30_000)

    def search(self, query: str) -> None:
        self.page.get_by_placeholder(SEARCH_PLACEHOLDER).first.fill(query)
        self.page.wait_for_timeout(800)

    def row(self, name: str) -> Locator:
        return self.page.locator("table tbody tr").filter(
            has=self.page.get_by_text(re.compile(rf"^\s*{re.escape(name)}\s*$", re.I))
        ).first

    def create(self, *, name: str, weight: int, description: str, syllabus: str | None = None) -> None:
        """``syllabus`` matches the option label ("Grade 1 - English (Second term
        2025/2026)"); None picks the first one offered."""
        self.page.get_by_role("button", name=ADD_BUTTON).first.click()
        modal = self._modal(ADD_MODAL)
        self._fill(modal, name=name, weight=weight, description=description)
        modal.locator(".ant-select").first.click()
        options = self.page.locator(VISIBLE_OPTION)
        (options.filter(has_text=syllabus) if syllabus else options).first.click()
        modal.get_by_role("button", name=re.compile(r"^\s*Create\s*$", re.I)).click()
        self.expect_toast(CREATED_TOAST, timeout_ms=25_000)
        expect(modal).to_be_hidden(timeout=15_000)

    def edit(self, name: str, *, new_name: str, weight: int, description: str) -> None:
        self._row_action(name, "Edit")
        modal = self._modal(EDIT_MODAL)
        self._fill(modal, name=new_name, weight=weight, description=description)
        modal.get_by_role("button", name=re.compile(r"^\s*Update\s*$", re.I)).click()
        self.expect_toast(UPDATED_TOAST, timeout_ms=25_000)
        expect(modal).to_be_hidden(timeout=15_000)

    def delete(self, name: str) -> None:
        self._row_action(name, "Delete")
        modal = self._modal(DELETE_MODAL)
        modal.get_by_role("button", name=re.compile(r"^\s*Delete\s*$", re.I)).click()
        self.expect_toast(DELETED_TOAST, timeout_ms=25_000)
        expect(self.row(name)).to_have_count(0, timeout=20_000)

    # ───────────────────────── internals ─────────────────────────

    def _modal(self, title: str) -> Locator:
        modal = self.page.locator(".ant-modal").filter(has_text=title).last
        expect(modal).to_be_visible(timeout=15_000)
        return modal

    def _fill(self, modal: Locator, *, name: str, weight: int, description: str) -> None:
        modal.get_by_placeholder("Enter category name").fill(name)
        modal.get_by_placeholder("Enter weight percentage").fill(str(weight))
        modal.get_by_placeholder("Enter category description").fill(description)

    def _row_action(self, name: str, item: str) -> None:
        row = self.row(name)
        expect(row).to_be_visible(timeout=30_000)
        row.get_by_role("button").last.click()
        self.page.get_by_role("menuitem", name=re.compile(rf"^\s*{item}\s*$", re.I)).first.click()
