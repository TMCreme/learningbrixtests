"""Open a list of /module/ pages one after another and record what breaks.

Shared by the per-role sweeps (tests/modules/*/test_*_sweep.py). One login,
one pass over every route, and every problem collected and reported together
at the end, rather than one test (and one login) per page.

A page counts as broken when any of these happen while it loads:
  * it redirects away (to /unauthorized, /module/no-access, the login page, …)
  * it renders the app's PageError panel ("Failed to load …")
  * the browser throws an uncaught JavaScript error
  * the backend answers a request with a 4xx or 5xx, or never answers it

Strictly read-only: pages are only opened, never edited.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from playwright.sync_api import Page, Response

from tests.pages.base import goto_module

# PageError (components/common/PageError.tsx) is the only element in the app
# drawn on this tinted destructive circle.
PAGE_ERROR = '[class*="bg-destructive/10"]'
HEADING = "main h1, main h2, main h3, h1, h2"
# Time for a page's own data requests to land after its heading renders, so a
# late PageError or failed request is still caught on this page. A page that
# fails the first pass is reopened once with the longer wait: against the slow
# Heroku backend, 16 of 50 pages showed "Failed to load" in one fast pass, yet
# every one loaded cleanly when reopened alone.
SETTLE_MS = 3_000
RECHECK_SETTLE_MS = 8_000

# Errors only `next dev` throws, never a production build. React 19.2's dev
# Performance tracks call performance.measure() per component, and a component
# that redirect()s during render (messages/page.tsx) can end up with a negative
# start time.
DEV_ONLY_JS_ERRORS = re.compile(r"Failed to execute 'measure' on 'Performance'.*negative time stamp")


# Collapsed sidebar groups (NavDropdown) render their links only once opened;
# the chevron turns (rotate-180) when a group is open.
COLLAPSED_GROUP = "nav button:has(svg.lucide-chevron-down:not(.rotate-180))"
SIDEBAR_LINK = 'nav a[href^="/module/"]'


def _path(url: str) -> str:
    return re.sub(r"^https?://[^/]+", "", url).split("?")[0]


class PageSweep:
    def __init__(self, page: Page, frontend_base_url: str, *,
                 forwards: Mapping[str, str] | None = None,
                 expected_http: Mapping[str, Sequence[str]] | None = None) -> None:
        """``expected_http`` maps a route to backend responses that page is
        meant to get and handles itself, written as they are reported
        (e.g. "404 GET /api/v1/families/me"); they are not counted as problems."""
        self.page = page
        self.frontend_base_url = frontend_base_url
        self.forwards = dict(forwards or {})
        self.expected_http = {route: set(lines) for route, lines in (expected_http or {}).items()}
        self._js: list[str] = []
        self._http: list[str] = []
        page.on("pageerror", self._on_page_error)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_request_failed)

    def _on_page_error(self, error) -> None:
        message = str(error).splitlines()[0]
        if not DEV_ONLY_JS_ERRORS.search(message):
            self._js.append(message[:160])

    def _on_response(self, response: Response) -> None:
        if "/api/" in response.url and response.status >= 400:
            self._http.append(f"{response.status} {response.request.method} {_path(response.url)}")

    def _on_request_failed(self, request) -> None:
        # ERR_ABORTED is the browser cancelling in-flight requests (including
        # the always-open notifications stream) when the sweep navigates on.
        if "/api/" in request.url and "ERR_ABORTED" not in str(request.failure):
            self._http.append(f"no response ({request.failure}) {request.method} {_path(request.url)}")

    def check(self, route: str, settle_ms: int = SETTLE_MS) -> list[str]:
        """Open /module/<route> and return what went wrong (empty = clean)."""
        self._js.clear()
        self._http.clear()
        found: list[str] = []
        try:
            goto_module(self.page, self.frontend_base_url, route)
            self.page.locator(HEADING).first.wait_for(state="visible", timeout=20_000)
            self.page.wait_for_timeout(settle_ms)
        except Exception as exc:  # noqa: BLE001 — record and keep sweeping
            found.append(f"did not render a heading ({type(exc).__name__})")

        path = _path(self.page.url).rstrip("/")
        if path not in (f"/module/{route}", f"/module/{self.forwards.get(route, route)}"):
            found.append(f"ended up at {path}")
        panels = self.page.locator(PAGE_ERROR)
        if panels.count():
            title = panels.first.locator("xpath=../..").locator("h3").first
            found.append(f"error panel: {title.inner_text().strip() if title.count() else '?'}")
        found += [f"JS error: {e}" for e in self._js]
        expected = self.expected_http.get(route, set())
        found += [f"backend {r}" for r in dict.fromkeys(self._http) if r not in expected]
        return found

    def run(self, routes: Mapping[str, str], *, known_issues: Mapping[str, str],
            who: str) -> None:
        """Check every route, reopen first-pass failures once, and fail on any
        problem that is not a known issue. ``routes`` maps label → route."""
        first_pass = {label: route for label, route in routes.items() if self.check(route)}

        problems: list[str] = []
        known: list[str] = []
        for label, route in first_pass.items():
            found = self.check(route, RECHECK_SETTLE_MS)
            if not found:
                continue
            line = f"{label} (/module/{route}): " + "; ".join(found)
            if route in known_issues:
                known.append(f"{line}\n      known issue: {known_issues[route]}")
            else:
                problems.append(line)

        print(f"\n{who} sweep: {len(routes)} pages, "
              f"{len(first_pass)} reopened after a first-pass failure, "
              f"{len(known)} known issues, {len(problems)} new problems")
        for line in known:
            print(f"  {line}")
        assert not problems, (
            f"{len(problems)} of {len(routes)} {who} pages had problems "
            f"(each failed twice):\n  " + "\n  ".join(problems)
        )


def sidebar_routes(page: Page, frontend_base_url: str) -> dict[str, str]:
    """label → route for every link in the signed-in user's sidebar."""
    goto_module(page, frontend_base_url, "home")
    page.locator(SIDEBAR_LINK).first.wait_for(state="visible", timeout=30_000)
    for _ in range(30):  # one group per pass; each click re-renders the nav
        collapsed = page.locator(COLLAPSED_GROUP)
        if not collapsed.count():
            break
        collapsed.first.click()
    routes: dict[str, str] = {}
    for link in page.locator(SIDEBAR_LINK).all():
        route = link.get_attribute("href").split("?")[0].removeprefix("/module/").rstrip("/")
        label = re.sub(r"\s+", " ", link.inner_text()).strip() or route
        routes.setdefault(label, route)
    return routes
