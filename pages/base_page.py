import logging
import os
import time
from datetime import datetime
from pathlib import Path
from utils.exceptions import NavigationError
from utils.smart_locator import SmartLocator
from playwright._impl._errors import TargetClosedError

class BasePage:
    def __init__(self, page):
        self.page = page
        self.logger = logging.getLogger(self.__class__.__name__)
        self.locator = SmartLocator(page=page, logger=self.logger, timeout_ms=15_000)

    def _ensure_page_alive(self) -> None:
        if not self.page:
            return
        try:
            if self.page.is_closed():
                self.logger.warning("Page was closed; creating a new page from context")
                self.page = self.page.context.new_page()
        except Exception:
            return

    def open_url(self, url, *, attempts: int = 3):
        self.logger.info(f"Navigating to {url}")
        last_err: Exception | None = None
        for i in range(attempts):
            try:
                self._ensure_page_alive()
                self.page.goto(url, wait_until="domcontentloaded")
                return self.page
            except TargetClosedError as e:
                last_err = e
                self.logger.warning("Navigation target closed on attempt %s/%s", i + 1, attempts)
                self._ensure_page_alive()
                time.sleep(min(4.0, 0.5 * (2**i)))
            except Exception as e:
                last_err = e
                self.logger.warning("Navigation failed on attempt %s/%s: %s", i + 1, attempts, e)
                time.sleep(min(4.0, 0.5 * (2**i)))
        raise NavigationError(f"Failed navigating to {url}") from last_err

    def save_debug_artifacts(self, name: str) -> None:
        """
        Best-effort: save screenshot + HTML to the current run's reports folder.
        This is intentionally defensive (may be called when the page is half-broken/closing).
        """
        reports_dir = os.environ.get("REPORTS_DIR")
        if not reports_dir:
            return
        out_dir = Path(reports_dir) / "screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (name or "artifact"))
        png_path = out_dir / f"{safe}_{ts}.png"
        html_path = out_dir / f"{safe}_{ts}.html"
        try:
            self.page.screenshot(path=str(png_path), full_page=True)
        except Exception:
            pass
        try:
            html_path.write_text(self.page.content() or "", encoding="utf-8")
        except Exception:
            pass

    def current_window_handle(self) -> str:
        # Playwright: pages don't expose window handles; return page url as an identifier.
        return self.page.url

    def window_handles(self) -> list[str]:
        # Not applicable in Playwright; maintained for compatibility.
        return []

    def wait_for_new_window(self, previous_handles: list[str], timeout_s: int = 10) -> str | None:
        return None

    def switch_to_window(self, handle: str) -> None:
        return None

    def close_current_window_and_switch_back(self, handle_to_return: str) -> None:
        # In Playwright we close pages explicitly in flow code.
        return None





