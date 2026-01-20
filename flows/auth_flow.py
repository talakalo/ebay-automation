from __future__ import annotations

from dataclasses import dataclass
import logging
import re

from utils.exceptions import ElementActionError, SiteBlockedError
from utils.smart_locator import LocatorSpec, SmartLocator


@dataclass(frozen=True)
class Credentials:
    username: str
    password: str


class AuthFlow:
    """
    For this assessment we support guest runs by default.
    If credentials are provided in a scenario, a real login page object can be added later.
    """

    def __init__(self, page):
        self.page = page
        self.logger = logging.getLogger(self.__class__.__name__)
        self.locator = SmartLocator(page=page, logger=self.logger, timeout_ms=10_000)

    def ensure_authenticated(self, base_url: str, creds: Credentials | None = None) -> None:
        # Guest/no-op for now (explicitly documented in README).
        if creds is None:
            return

        login_url = "https://signin.ebay.com/ws/eBayISAPI.dll?SignIn"
        try:
            self.page.goto(login_url, wait_until="domcontentloaded")
        except Exception as e:
            raise ElementActionError("Failed to open login page") from e

        try:
            src = (self.page.content() or "").lower()
            if "checking your browser" in src or "ifh-captcha" in src:
                raise SiteBlockedError("eBay verification page detected during login")
        except Exception:
            pass

        username_input = LocatorSpec.from_any(
            "auth.username",
            [
                "css=#userid",
                "css=input[name='userid']",
            ],
        )
        continue_btn = LocatorSpec.from_any(
            "auth.continue",
            [
                "css=#signin-continue-btn",
                "css=button[name='signin-continue-btn']",
            ],
        )
        password_input = LocatorSpec.from_any(
            "auth.password",
            [
                "css=#pass",
                "css=input[type='password']",
            ],
        )
        signin_btn = LocatorSpec.from_any(
            "auth.signin",
            [
                "css=#sgnBt",
                "css=button[type='submit']",
            ],
        )

        try:
            self.locator.type(username_input, creds.username, clear=True)
            try:
                self.locator.click(continue_btn)
            except Exception:
                pass
            self.locator.type(password_input, creds.password, clear=True)
            self.locator.click(signin_btn)
        except Exception as e:
            raise ElementActionError("Login flow failed to submit credentials") from e

        try:
            self.page.wait_for_url(re.compile(r"^(?!.*signin).*ebay\.com"), timeout=15_000)
        except Exception:
            # If still on signin page, treat as failure
            if "signin" in (self.page.url or ""):
                raise ElementActionError("Login did not complete; still on sign-in page")
            return

