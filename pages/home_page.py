from pages.base_page import BasePage
from utils.exceptions import ElementActionError
from utils.smart_locator import LocatorSpec

class HomePage(BasePage):
    SEARCH_INPUT = LocatorSpec.from_any(
        "home.search_input",
        [
            "css=#gh-ac",
            "css=input[aria-label*='Search' i]",
            "css=input[placeholder*='Search for anything' i]",
        ],
    )

    def open(self, url):
        self.open_url(url)
        return self

    def search_for(self, item):
        try:
            self.locator.type(self.SEARCH_INPUT, item, clear=True)
            self.page.keyboard.press("Enter")
        except Exception as e:
            raise ElementActionError(f"Failed performing search_for({item!r})") from e





