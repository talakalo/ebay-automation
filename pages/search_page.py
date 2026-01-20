import re
import logging
from pages.base_page import BasePage
from utils.exceptions import SiteBlockedError
from utils.exceptions import ElementActionError
from pages.home_page import HomePage
from config.settings import build_search_url
from config.settings import BASE_URL
from utils.smart_locator import LocatorSpec
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

class SearchPage(BasePage):
    def __init__(self, page):
        super().__init__(page)
        # Map href -> listing id for faster, stable clicks via data-listingid.
        self.listing_id_by_href: dict[str, str] = {}

    # Selectors
    RESULTS = LocatorSpec.from_any(
        "search.results",
        [
            "css=ul.srp-results li.s-item",
            "css=#srp-river-results li.s-item",
            "xpath=//li[contains(@class,'s-item')]",
            "xpath=//li[starts-with(@id,'item') or contains(@class,'s-item')]",
        ],
    )
    LINK = LocatorSpec.from_any(
        "search.item_link",
        [
            "css=a.s-item__link",
            "xpath=.//a[contains(@class,'s-item__link')]",
        ],
    )
    PRICE = LocatorSpec.from_any(
        "search.item_price",
        [
            "css=.s-item__price",
            "xpath=.//*[contains(@class,'s-item__price')]",
        ],
    )
    CAPTCHA_HINT = LocatorSpec.from_any(
        "search.captcha_hint",
        [
            "css=.ifh-captcha",
            "css=iframe[title*='captcha' i]",
        ],
    )
    NEXT_PAGE = LocatorSpec.from_any(
        "search.next_page",
        [
            # common eBay SRP next button patterns
            "css=a.pagination__next",
            "css=a[aria-label*='Next' i]",
            "css=a[aria-label='Go to next search page']",
            "xpath=//a[contains(@class,'pagination__next') or contains(@aria-label,'next') or contains(@aria-label,'Next')]",
        ],
    )

    # Optional UI price filter (min/max inputs)
    PRICE_MIN_INPUT = LocatorSpec.from_any(
        "search.price_min_input",
        [
            "css=input[aria-label*='Minimum Value' i]",
            "css=input[placeholder*='Min' i]",
            "xpath=//input[contains(translate(@aria-label,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'min')]",
        ],
    )
    PRICE_MAX_INPUT = LocatorSpec.from_any(
        "search.price_max_input",
        [
            "css=input[aria-label*='Maximum Value' i]",
            "css=input[aria-label*='Maximum Value in ILS' i]",
            "css=input[id*='endParamValue']",
            "css=input[placeholder*='Max' i]",
            "xpath=//input[contains(translate(@aria-label,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'max')]",
        ],
    )
    PRICE_APPLY = LocatorSpec.from_any(
        "search.price_apply",
        [
            "css=button[aria-label*='Submit price range' i]",
            "css=button[type='submit']",
            "xpath=//button[contains(.,'Go') or contains(.,'Apply') or @type='submit']",
        ],
    )

    ITEM_PRICE_SELECTORS = (
        "xpath=.//*[contains(@class,'s-item__price')]",
        "css=.s-item__price",
        "xpath=.//*[contains(@class,'price')]",
    )
    ITEM_LINK_SELECTORS = (
        "xpath=.//a[contains(@class,'s-item__link')]",
        "css=a.s-item__link",
        "xpath=.//a[contains(@class,'link')]",
    )

    @staticmethod
    def extract_item_id(url: str) -> str | None:
        m = re.search(r"/itm/(\d+)", url or "")
        return m.group(1) if m else None

    def _looks_blocked(self) -> bool:
        src = (self.page.content() or "").lower()
        if "ifh-captcha" in src:
            return True
        if "checking your browser" in src:
            return True
        if "navigator.webdriver" in src or "isautomated" in src:
            return True
        try:
            self.locator.locator(self.CAPTCHA_HINT)
            return True
        except Exception:
            return False

    def pause_for_manual_verification_if_supported(self) -> None:
        """
        If running headed with Playwright inspector available, this pauses execution so a human can solve
        verification/CAPTCHA in the open browser, then resume.
        """
        try:
            self.page.pause()
        except Exception:
            return

    def open_search(self, base_url: str, category: str, price: int) -> None:
        """Navigate directly to the results URL using the shared template."""
        self.open_url(build_search_url(base_url=base_url, category=category, price=price))

    def open_search_via_home(self, base_url: str, query: str) -> None:
        """
        More realistic entry point: go to home page and perform a UI search.
        This can reduce fragility vs directly deep-linking into SRP URLs.
        """
        HomePage(self.page).open(base_url).search_for(query)
        self.page.wait_for_load_state("domcontentloaded")

    def apply_price_filter_if_present(self, max_price: int, min_price: int | None = None) -> None:
        """
        Requirement: if there is a price filter on the page, use it.
        Best-effort: fill max input and apply. If not present, do nothing.
        """
        try:
            if min_price is not None:
                min_loc = self.locator.locator(self.PRICE_MIN_INPUT)
                min_loc.first.fill(str(min_price))
        except Exception:
            pass
        try:
            max_loc = self.locator.locator(self.PRICE_MAX_INPUT)
        except Exception:
            return
        try:
            # Ensure the max input is filled (some pages render it empty even after filter)
            max_loc.first.fill("")
            max_loc.first.type(str(max_price))
        except Exception:
            return
        applied = False
        try:
            # Some SRPs apply filters via a navigation, others update in-place.
            with self.page.expect_navigation(wait_until="domcontentloaded", timeout=5_000):
                self.locator.click(self.PRICE_APPLY)
            applied = True
        except Exception:
            # If no apply button or no navigation, rely on URL parameter already used.
            try:
                self.locator.click(self.PRICE_APPLY)
                self.page.wait_for_timeout(500)
                applied = True
            except Exception:
                pass
        # If apply button is not present or didn't submit, press Enter in the max box.
        if not applied:
            try:
                max_loc.first.press("Enter")
            except Exception:
                return
        # If the max field is still empty, try one more time
        try:
            current_val = (max_loc.first.input_value() or "").strip()
            if not current_val:
                max_loc.first.fill(str(max_price))
                max_loc.first.press("Enter")
        except Exception:
            return

    def search_items_by_name_under_price(self, query: str, max_price: int, limit: int = 5, base_url: str | None = None) -> list[str]:
        """
        High-level API:
        - navigate to results page for `query` with max price filter
        - return up to `limit` item URLs whose listed price is <= max_price
        """
        base_url = base_url or BASE_URL
        self.listing_id_by_href = {}
        # Prefer UI-based navigation; fall back to deep link if needed.
        try:
            self.open_search_via_home(base_url=base_url, query=query)
        except Exception as e:
            try:
                self.logger.warning("UI search failed; falling back to direct URL: %s", e)
                self.save_debug_artifacts("UI_SEARCH_FAILED")
            except Exception:
                pass
            self.open_search(base_url, category=query, price=max_price)
        self.apply_price_filter_if_present(max_price, min_price=0)

        collected: list[str] = []
        seen: set[str] = set()
        page_idx = 0

        while len(collected) < limit and page_idx < 5:
            page_idx += 1
            # Scan the full page; don't stop at `limit` per page (to satisfy "if fewer than 5, page next").
            for href in self.get_items_under_price(max_price=max_price, count=80):
                if href in seen:
                    continue
                seen.add(href)
                collected.append(href)
                if len(collected) >= limit:
                    break

            if len(collected) >= limit:
                break

            # Try pagination: click Next if present; otherwise stop.
            try:
                next_loc = self.locator.locator(self.NEXT_PAGE)
            except Exception:
                break

            try:
                with self.page.expect_navigation(wait_until="domcontentloaded", timeout=6_000):
                    next_loc.first.click()
            except Exception:
                # if pagination click fails, stop gracefully
                break

        return collected[:limit]

    def click_product_from_results(self, item_id: str | None, href: str | None = None, listing_id: str | None = None):
        """
        Click a product link on the results page.
        If it opens a new tab, returns that new Page; otherwise returns the same Page.
        Returns (origin_page, product_page, opened_new_tab).
        """
        origin_page = self.page
        link = None
        # Prefer stable listing id click when available.
        listing_id = listing_id or (href and self.listing_id_by_href.get(href))
        if listing_id:
            link_spec = LocatorSpec.from_any(
                f"search.item_link.listing.{listing_id}",
                [
                    f"css=[data-listingid='{listing_id}'] a",
                    f"xpath=//*[@data-listingid='{listing_id}']//a",
                ],
            )
            link = self.locator.locator(link_spec).first
        if not link and item_id:
            link_spec = LocatorSpec.from_any(
                f"search.item_link.{item_id}",
                [
                    f"xpath=//a[contains(@href, '/itm/{item_id}')]",
                    f"css=a[href*='/itm/{item_id}']",
                ],
            )
            link = self.locator.locator(link_spec).first
        if not link:
            raise ElementActionError("Could not resolve product link from results")

        try:
            with origin_page.expect_popup(timeout=3_000) as pop:
                link.click()
            product_page = pop.value
            product_page.wait_for_load_state("domcontentloaded")
            return origin_page, product_page, True
        except PlaywrightTimeoutError:
            # Same-tab navigation (don't click again to avoid double navigation)
            origin_page.wait_for_load_state("domcontentloaded")
            return origin_page, origin_page, False

    def search_and_click_items_under_price(self, query: str, max_price: int, limit: int = 5, base_url: str | None = None) -> list[dict]:
        """
        High-level API:
        - navigate to results
        - collect up to `limit` items under price
        - for each item, click it (may open new tab) and switch to that tab

        Returns a list of dicts: {href, item_id, origin_handle, new_handle}
        """
        hrefs = self.search_items_by_name_under_price(query=query, max_price=max_price, limit=limit, base_url=base_url)
        results: list[dict] = []
        for href in hrefs:
            item_id = self.extract_item_id(href)
            if not item_id:
                continue
            origin, new_handle = self.click_product_from_results(item_id)
            results.append({"href": href, "item_id": item_id, "origin_handle": origin, "new_handle": new_handle})
        return results

    def get_items_under_price(self, max_price, count=5):
        """Finds items that are cheaper than max_price."""
        logger = logging.getLogger(__name__)
        
        # Wait for the result list
        try:
            # Use a faster locator for results (shorter timeout to reduce slow retries).
            from utils.smart_locator import SmartLocator
            fast = SmartLocator(page=self.page, logger=self.logger, timeout_ms=7_000, attempts=2)
            fast.locator(self.RESULTS)
        except Exception as e:
            # If results are already in DOM under a different container, continue best-effort.
            try:
                if self.page.locator("css=li.s-item").count() > 0:
                    pass
                else:
                    raise e
            except Exception:
                # Capture evidence before doing anything else (page can get closed by verification flows).
                self.save_debug_artifacts("SEARCH_RESULTS_NOT_FOUND")
                # Be defensive: if the page/context gets closed unexpectedly, .title()/.content() can raise.
                try:
                    title = (self.page.title() or "").strip()
                except Exception:
                    title = "(unavailable)"
                try:
                    url = self.page.url
                except Exception:
                    url = "(unavailable)"
                try:
                    blocked = self._looks_blocked()
                except Exception:
                    blocked = True
                if blocked:
                    self.save_debug_artifacts("SITE_BLOCKED")
                    raise SiteBlockedError(f"eBay likely blocked the session (url={url!r}, title={title!r})") from e
                raise ElementActionError(f"Search results not found (url={url!r}, title={title!r})") from e
        # best-effort: find all cards with fallback (min_count=1)
        try:
            items = self.locator.find_all(self.RESULTS, min_count=1)
        except Exception:
            items = [self.page.locator("css=li.s-item").nth(i) for i in range(self.page.locator("css=li.s-item").count())]
        logger.info(f"Found {len(items)} items on the page")

        urls = []
        for item in items:
            try:
                # item is a Locator (card). Read price within card (XPath then CSS).
                price_text = self._first_inner_text(item, self.ITEM_PRICE_SELECTORS, timeout_ms=2_000)
                if not price_text:
                    continue
                
                # Extract first numeric token (handles ranges like "4.24 to 8.35")
                nums = re.findall(r"\d+(?:\.\d+)?", price_text.replace(",", ""))
                if not nums:
                    continue
                price = float(nums[0])
                if price <= max_price:
                    href = self._first_attribute(item, self.ITEM_LINK_SELECTORS, "href", timeout_ms=2_000)
                    # Basic validation that it's a real item link
                    if href and "/itm/" in href:
                        try:
                            listing_id = item.get_attribute("data-listingid")
                            if listing_id:
                                self.listing_id_by_href[href] = listing_id
                        except Exception:
                            pass
                        urls.append(href)
            except Exception:
                continue
                
            if len(urls) >= count:
                break
                
        return urls

    def _first_inner_text(self, item, selectors: tuple[str, ...], timeout_ms: int = 2000) -> str | None:
        for sel in selectors:
            try:
                return item.locator(sel).first.inner_text(timeout=timeout_ms)
            except Exception:
                continue
        return None

    def _first_attribute(self, item, selectors: tuple[str, ...], name: str, timeout_ms: int = 2000) -> str | None:
        for sel in selectors:
            try:
                return item.locator(sel).first.get_attribute(name, timeout=timeout_ms)
            except Exception:
                continue
        return None


