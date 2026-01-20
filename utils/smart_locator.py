from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError


@dataclass(frozen=True)
class LocatorCandidate:
    """
    Playwright selector candidate. Examples:
    - "css=input#gh-ac"
    - "xpath=//a[contains(@href, '/itm/123')]"
    - "text=Add to cart"
    """

    selector: str
    name: str | None = None


@dataclass(frozen=True)
class LocatorSpec:
    key: str
    candidates: tuple[LocatorCandidate, ...]

    @staticmethod
    def from_any(key: str, candidates: Iterable[str | LocatorCandidate]) -> "LocatorSpec":
        parsed: list[LocatorCandidate] = []
        for c in candidates:
            if isinstance(c, LocatorCandidate):
                parsed.append(c)
            else:
                parsed.append(LocatorCandidate(selector=str(c)))
        if len(parsed) < 2:
            raise ValueError(f"LocatorSpec '{key}' must define at least 2 candidates")
        return LocatorSpec(key=key, candidates=tuple(parsed))


class SmartLocator:
    def __init__(
        self,
        page: Page,
        logger,
        timeout_ms: int = 15_000,
        attempts: int = 3,
        backoff_base_s: float = 0.5,
        backoff_cap_s: float = 4.0,
    ):
        self.page = page
        self.logger = logger
        self.timeout_ms = timeout_ms
        self.attempts = attempts
        self.backoff_base_s = backoff_base_s
        self.backoff_cap_s = backoff_cap_s

    def _sleep_backoff(self, attempt_idx: int) -> None:
        time.sleep(min(self.backoff_cap_s, self.backoff_base_s * (2**attempt_idx)))

    def _save_failure_screenshot(self, key: str) -> None:
        reports_dir = os.environ.get("REPORTS_DIR")
        if not reports_dir:
            return
        out_dir = os.path.join(reports_dir, "screenshots")
        try:
            os.makedirs(out_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(out_dir, f"LOCATOR_FAILED_{key}_{ts}.png")
            self.page.screenshot(path=path, full_page=True)
        except Exception:
            return

    def _resolve(self, spec: LocatorSpec, *, min_count: int | None = None) -> Locator:
        last_err: Exception | None = None
        for attempt in range(self.attempts):
            self.logger.info("Locator[%s] attempt %s/%s", spec.key, attempt + 1, self.attempts)
            for idx, cand in enumerate(spec.candidates):
                try:
                    self.logger.info("Locator[%s] candidate %s/%s using %s", spec.key, idx + 1, len(spec.candidates), cand.selector)
                    loc = self.page.locator(cand.selector)
                    # Require at least 1 match
                    loc.first.wait_for(state="attached", timeout=self.timeout_ms)
                    if min_count is not None and loc.count() < min_count:
                        raise PlaywrightTimeoutError(f"count<{min_count}")
                    self.logger.info("Locator[%s] success using %s", spec.key, cand.selector)
                    return loc
                except PlaywrightTimeoutError as e:
                    last_err = e
                    self.logger.warning("Locator[%s] failed using %s: Timeout", spec.key, cand.selector)
            self._sleep_backoff(attempt)

        self._save_failure_screenshot(spec.key)
        raise PlaywrightTimeoutError(f"All locator candidates failed for '{spec.key}'") from last_err

    def locator(self, spec: LocatorSpec) -> Locator:
        return self._resolve(spec)

    def click(self, spec: LocatorSpec) -> None:
        loc = self._resolve(spec)
        loc.first.click(timeout=self.timeout_ms)

    def type(self, spec: LocatorSpec, text: str, clear: bool = True) -> None:
        loc = self._resolve(spec)
        if clear:
            loc.first.fill("", timeout=self.timeout_ms)
        loc.first.type(text, timeout=self.timeout_ms)

    def find_all(self, spec: LocatorSpec, min_count: int = 1) -> list[Locator]:
        loc = self._resolve(spec, min_count=min_count)
        count = loc.count()
        self.logger.info("Locator[%s] find_all success (count=%s)", spec.key, count)
        return [loc.nth(i) for i in range(count)]

