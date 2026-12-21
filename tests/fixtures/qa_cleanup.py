"""Remove records the suite left behind on a shared school.

Tests that write on a real school (Lincoln International School) name every
record with ``QA_PREFIX`` and delete it through the UI as part of the test. If
a test fails partway, its record stays behind; ``delete_leftovers`` finds and
deletes any such record through the API, so the next run (and the school's
admins) start clean. It only ever touches records whose name starts with
``QA_PREFIX``.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from tests.fixtures.api_client import BackendAPI

log = logging.getLogger(__name__)

QA_PREFIX = "QA Test"


def _items(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("results", "data", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def delete_leftovers(
    api: BackendAPI,
    token: str,
    *,
    list_path: str,
    delete_path: str,
    name_keys: Iterable[str] = ("name", "title"),
    params: dict[str, Any] | None = None,
) -> list[str]:
    """Delete every record at ``list_path`` whose name starts with QA_PREFIX.

    ``delete_path`` is formatted with the record's ``id``, e.g.
    ``"/lessons/{id}"``. Returns the names deleted. Never raises: cleanup must
    not hide the test's own result.
    """
    deleted: list[str] = []
    try:
        response = api.get(list_path, token=token, params={"skip": 0, "limit": 1000, **(params or {})})
        if response.status_code != 200:
            log.warning("qa_cleanup.list_failed %s %s", list_path, response.status_code)
            return deleted
        for item in _items(response.json()):
            name = next((str(item[k]) for k in name_keys if item.get(k)), "")
            # Case-insensitive: some endpoints re-case what they store ("Qa test …").
            if not name.lower().startswith(QA_PREFIX.lower()) or "id" not in item:
                continue
            result = api.delete(delete_path.format(id=item["id"]), token=token)
            if result.status_code < 300:
                deleted.append(name)
            else:
                log.warning("qa_cleanup.delete_failed %s %s", name, result.status_code)
    except Exception as exc:  # noqa: BLE001
        log.warning("qa_cleanup.error %s %s", list_path, exc)
    return deleted
