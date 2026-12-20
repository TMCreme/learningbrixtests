"""Existing role accounts (Student, Teacher, …) named in .env.

The suite cannot create its own users while the backend's email sending fails
(see the QA incident report), so role tests that need a real login use an
account made by hand, named by <ROLE>_EMAIL / <ROLE>_PASSWORD in .env. A test
using one is skipped when the account is not configured, or when its school's
subscription has expired (403 SUBSCRIPTION_EXPIRED blocks every login at that
school: the environment, not the page under test).
"""
from __future__ import annotations

import pytest

from tests.fixtures.api_client import BackendAPI, BackendAPIError, Credentials


def existing_account(api: BackendAPI, *, role: str, email: str, password: str) -> Credentials:
    prefix = role.upper()
    if not (email and password):
        pytest.skip(f"{prefix}_EMAIL / {prefix}_PASSWORD are not set in .env.")
    try:
        api.login(email, password)
    except BackendAPIError as exc:
        if "SUBSCRIPTION_EXPIRED" in str(exc):
            pytest.skip(f"The {role}'s school subscription has expired: {exc}")
        raise
    return Credentials(email=email, password=password, role_name=role)
