"""A stand-in for ExpressPay, so online payments are tested without real money.

The browser never talks to ExpressPay itself; our backend does. The app's
online-payment flow is:

  1. ``POST /payments/checkout`` (or ``/payments/checkout/send-link``): the
     backend asks ExpressPay to start a checkout and returns its
     ``checkout_url``.
  2. The browser does a full-page redirect to that URL, ExpressPay's own
     payment page.
  3. ExpressPay sends the payer back to ``/payments/return?ref=<order id>``,
     which polls ``GET /payments/checkout/<order id>/status``; the backend asks
     ExpressPay again each time.

``ExpressPayMock`` answers those backend calls in the browser itself
(Playwright request interception), so they never reach the backend and the
backend never reaches ExpressPay. Its ``checkout_url`` points straight at the
app's own return page, standing in for the payer finishing (or abandoning)
payment on ExpressPay's page.

Two safety nets, so a test can never move real money:
  * any other ``/payments/`` backend call is blocked, not passed through
  * any request to an ExpressPay host is blocked
Both are recorded, and ``assert_nothing_escaped`` fails the test on either.

What this cannot cover: the backend's own handling of a payment (recording it
against the fee, updating balances, ExpressPay's callback). Those happen
server-side and need a fake provider in the backend itself.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlparse

from playwright.sync_api import Page, Route

CHECKOUT = re.compile(r"/api/v\d+/payments/checkout/?(\?|$)")
SEND_LINK = re.compile(r"/api/v\d+/payments/checkout/send-link/?(\?|$)")
STATUS = re.compile(r"/api/v\d+/payments/checkout/(?P<order_id>[^/?]+)/status/?(\?|$)")
ANY_PAYMENTS_CALL = re.compile(r"/api/v\d+/payments/")


def _is_expresspay_host(url: str) -> bool:
    return "expresspay" in (urlparse(url).hostname or "").lower()


@dataclass
class ExpressPayMock:
    page: Page
    frontend_base_url: str
    # Statuses the status endpoint answers, one per poll; the last repeats.
    statuses: list[str] = field(default_factory=lambda: ["approved"])
    # (http status, detail) to answer checkout/send-link with instead of success.
    checkout_failure: tuple[int, str] | None = None
    # (http status) to answer the status endpoint with instead of a status.
    status_failure: int | None = None

    checkout_requests: list[dict] = field(default_factory=list)
    send_link_requests: list[dict] = field(default_factory=list)
    status_polls: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    _amounts: dict[str, float] = field(default_factory=dict)

    def install(self) -> "ExpressPayMock":
        # Context-level so a popup or new tab is covered too. Registered
        # broadest first: Playwright tries the most recently added route first.
        context = self.page.context
        context.route(lambda url: _is_expresspay_host(url), self._block)
        context.route(ANY_PAYMENTS_CALL, self._handle)
        return self

    # ───────────────────────── handlers ─────────────────────────

    def _block(self, route: Route) -> None:
        self.blocked.append(f"{route.request.method} {route.request.url}")
        route.abort("blockedbyclient")

    def _handle(self, route: Route) -> None:
        request = route.request
        url = request.url
        if request.method == "POST" and SEND_LINK.search(url):
            self.send_link_requests.append(request.post_data_json or {})
            return self._answer_checkout(route, request.post_data_json or {})
        if request.method == "POST" and CHECKOUT.search(url):
            self.checkout_requests.append(request.post_data_json or {})
            return self._answer_checkout(route, request.post_data_json or {})
        match = STATUS.search(url)
        if request.method == "GET" and match:
            return self._answer_status(route, match["order_id"])
        if request.method == "OPTIONS":  # CORS preflight for the calls above
            return route.fulfill(status=204, headers=self._cors())
        self._block(route)

    def _answer_checkout(self, route: Route, body: dict) -> None:
        if self.checkout_failure:
            code, detail = self.checkout_failure
            return self._json(route, code, {"detail": detail})
        order_id = f"QA-MOCK-{uuid.uuid4().hex[:12].upper()}"
        self._amounts[order_id] = float(body.get("amount") or 0)
        return self._json(route, 200, {
            "order_id": order_id,
            "checkout_url": self.return_url(order_id),
            "status": "pending",
        })

    def _answer_status(self, route: Route, order_id: str) -> None:
        self.status_polls.append(order_id)
        if self.status_failure:
            return self._json(route, self.status_failure, {"detail": "mocked failure"})
        status = self.statuses[min(len(self.status_polls), len(self.statuses)) - 1]
        return self._json(route, 200, {
            "order_id": order_id,
            "status": status,
            "amount": self._amounts.get(order_id, 0.0),
        })

    # ───────────────────────── helpers ──────────────────────────

    def return_url(self, order_id: str) -> str:
        """Where ExpressPay sends the payer back to."""
        return f"{self.frontend_base_url.rstrip('/')}/payments/return?ref={order_id}"

    def _cors(self) -> dict[str, str]:
        origin = self.frontend_base_url.rstrip("/")
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Access-Control-Allow-Headers": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        }

    def _json(self, route: Route, status: int, payload: dict) -> None:
        route.fulfill(status=status, content_type="application/json",
                      headers=self._cors(), body=json.dumps(payload))

    def assert_nothing_escaped(self) -> None:
        assert not self.blocked, (
            "Payment requests the mock did not expect were blocked (nothing reached "
            "ExpressPay or the backend's payment endpoints):\n  " + "\n  ".join(self.blocked)
        )
