"""Teacher → Subject & Topic: create, read, update, archive and delete topics,
as a real Teacher on Lincoln International School.

Two QA-prefixed topics are created in one batch for the first subject the
teacher's form offers, then one is edited and archived, and both are deleted.
Any copy a failed run left behind is deleted through the API before and after.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from tests.fixtures.api_client import BackendAPI, Credentials
from tests.fixtures.qa_cleanup import QA_PREFIX, delete_leftovers
from tests.fixtures.qa_cleanup import _items
from tests.pages.academics.topics import NAME_FIELD, TopicsPage

pytestmark = pytest.mark.teacher


@pytest.fixture
def topic_cleanup(backend_api: BackendAPI, teacher: Credentials) -> Iterator[None]:
    def sweep() -> None:
        token = backend_api.login(teacher.email, teacher.password)["access_token"]
        delete_leftovers(backend_api, token, list_path="/topics/",
                         delete_path="/topics/{id}", name_keys=("name",))
    sweep()
    yield
    sweep()


def test_teacher_creates_edits_archives_and_deletes_topics(
    teacher_page: Page, frontend_base_url: str, topic_cleanup: None
) -> None:
    tag = uuid.uuid4().hex[:6]
    first, second = f"{QA_PREFIX} Topic {tag} A", f"{QA_PREFIX} Topic {tag} B"
    renamed = f"{QA_PREFIX} Topic {tag} C"  # must not contain the old name

    topics = TopicsPage(teacher_page, frontend_base_url).open()
    topics.expect_no_load_failure()
    topics.show_topics()

    # Create two in one batch
    topics.open_add_form()
    subject = topics.choose_subject(re.compile(r".+"))
    topics.stage_topic(name=first, description="Parts of a plant.",
                       learning_outcomes="Name roots, stem and leaves.", duration_minutes=40)
    topics.stage_topic(name=second, description="How plants drink water.")
    topics.expect_staged_count(2)
    topics.submit_create()

    # Read. Narrowed by subject, not by search: the backend ignores the
    # topics search parameter (see the QA report).
    topics.filter_by_subject(subject)
    topics.expect_row(first)
    topics.expect_row(second)
    topics.expect_subject(first, subject)
    topics.expect_status(first, "active")

    # Update: the saved name comes back in the edit form, then rename it.
    # (Duration, outcomes etc. are not checked here: bulk create drops them;
    # see test_bulk_create_keeps_every_field below.)
    topics.open_edit_form(first)
    topics.expect_field(NAME_FIELD, first)
    topics.fill_edit_form(name=renamed, description="Parts of a plant, revised.",
                          duration_minutes=50)
    topics.submit_update()
    topics.filter_by_subject(subject)
    topics.expect_row(renamed)
    topics.expect_absent(first)

    # Archive one
    topics.archive_topic(second)
    topics.expect_status(second, "archived")

    # Delete both
    topics.delete_topic(renamed)
    topics.delete_topic(second)


@pytest.mark.xfail(strict=True, reason=(
    "Backend bug (Dec 20, 2026): POST /topics/bulk drops learning_outcomes, objectives, "
    "resources and duration_minutes, and gives every topic in a batch the same "
    "order_index. Remove this marker once fixed."
))
def test_bulk_create_keeps_every_field(
    backend_api: BackendAPI, teacher: Credentials, topic_cleanup: None
) -> None:
    """What the Add Topics form sends in one batch is what gets stored."""
    token = backend_api.login(teacher.email, teacher.password)["access_token"]
    topics = _items(backend_api.get("/topics/", token=token, params={"skip": 0, "limit": 100}).json())
    if not topics:
        pytest.skip("The teacher has no subject with topics to attach a batch to.")
    subject_id = topics[0]["subject_id"]
    tag = uuid.uuid4().hex[:6]
    sent = [
        {"name": f"{QA_PREFIX} Topic {tag} A", "description": "A", "learning_outcomes": "outcomes",
         "objectives": "objectives", "resources": "resources", "duration_minutes": 40},
        {"name": f"{QA_PREFIX} Topic {tag} B", "description": "B", "duration_minutes": 25},
    ]
    response = backend_api.post("/topics/bulk", token=token, json={"subject_id": subject_id, "topics": sent})
    assert response.status_code == 200, response.text[:300]
    stored = {t["name"]: t for t in response.json()}

    first = stored[sent[0]["name"]]
    assert first["duration_minutes"] == 40
    assert first["learning_outcomes"] == "outcomes"
    assert first["objectives"] == "objectives"
    assert first["resources"] == "resources"
    assert stored[sent[1]["name"]]["duration_minutes"] == 25
    assert first["order_index"] != stored[sent[1]["name"]]["order_index"], "batch topics share one order"
